/* A Waybar module without a face: while three fingers swipe between workspaces, it draws the
 * highlight of the workspace numbers on its way to the next one.
 *
 * Hyprland tells nobody about a swipe until it is over, so this reads the touchpad itself
 * (swipe/install.sh allows that) and follows the same rules as Hyprland 0.57's
 * UnifiedWorkspaceSwipeGesture.cpp, with its default settings. Everything else about the
 * highlight is in style.css. icons.c, in the same module, puts app icons over the numbers.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <glib-unix.h>
#include <libinput.h>
#include <libudev.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "bar.h"
#include "waybar_cffi_module.h"

#define FINGERS 3
#define DISTANCE 300.0  /* gestures:workspace_swipe_distance */
#define CANCEL 0.5      /* gestures:workspace_swipe_cancel_ratio */
#define FORCE_SPEED 30.0 /* gestures:workspace_swipe_min_speed_to_force */
#define LOCK 10.0       /* gestures:workspace_swipe_direction_lock_threshold */
#define SETTLE_MS 220.0 /* the rest of the way after letting go */
#define HOLD_MS 320.0   /* until style.css has finished its own, hidden, animation */

const size_t wbcffi_version = 2;

typedef struct {
  GtkContainer *root;
  GtkWidget *box, *from, *left, *right; /* set to NULL by GTK when they go away */
  gulong draw_id;
  guint tick, retry, source;
  struct libinput *li;
  int touchpads;
  Icons *icons;

  int fingers;          /* of the swipe that is going on, or 0 */
  gboolean decided, ours, upright, can_left, can_right;
  double total_x, total_y, delta, speed;
  int points, direction;

  gboolean settling;
  double shown, start, goal; /* -1 the workspace on the left, 0 this one, 1 the right one */
  gint64 released;
} Swipe;

/* --- the numbers in the bar --------------------------------------------- */

static double smooth(double t) {
  t = CLAMP(t, 0, 1);
  return t * t * (3 - 2 * t);
}

/* A theme can have its own colours for this, called swipe-fill and swipe-line. */
static void paint(cairo_t *cr, GtkWidget *w, const char *own, const char *color, double x, double y, double width, double height) {
  GdkRGBA c;
  GtkStyleContext *style = gtk_widget_get_style_context(w);
  if (width <= 0 || !(gtk_style_context_lookup_color(style, own, &c) || gtk_style_context_lookup_color(style, color, &c))) return;
  gdk_cairo_set_source_rgba(cr, &c);
  cairo_rectangle(cr, x, y, width, height);
  cairo_fill(cr);
}

/* Runs before the numbers are drawn, so this ends up below them. */
static gboolean on_draw(GtkWidget *box, cairo_t *cr, gpointer data) {
  Swipe *s = data;
  if (!s->from || !has_class(box, "swiping")) return FALSE;
  GtkAllocation b, f, t;
  gtk_widget_get_allocation(box, &b);
  gtk_widget_get_allocation(s->from, &f);
  /* On a bar at the side the numbers go down instead: along is the way they go. */
  gboolean upright = s->upright;
  GtkWidget *to = s->shown < 0 ? s->left : s->right;
  if (to) {
    gtk_widget_get_allocation(to, &t);
  } else { /* a new workspace: there is no number yet, so it leaves the row */
    t = f;
    if (upright) t.y += s->shown < 0 ? -f.height : f.height;
    else t.x += s->shown < 0 ? -f.width : f.width;
  }
  /* The front goes first and the back follows, so it stretches on the way like a drop. */
  double p = fabs(s->shown), front = smooth(p / 0.65), back = smooth((p - 0.35) / 0.65);
  double fl = f.x - b.x, fr = fl + f.width, tl = t.x - b.x, tr = tl + t.width;
  if (upright) fl = f.y - b.y, fr = fl + f.height, tl = t.y - b.y, tr = tl + t.height;
  gboolean right = s->shown >= 0;
  double l = fl + (tl - fl) * (right ? back : front), r = fr + (tr - fr) * (right ? front : back);
  /* The line is on the bar's inner side. */
  GtkWidget *bar = gtk_widget_get_toplevel(box);
  double x = f.x - b.x, y = f.y - b.y;
  if (upright) {
    paint(cr, box, "swipe-fill", "second-background", x, l, f.width, r - l);
    paint(cr, box, "swipe-line", "focused2", has_class(bar, "left") ? x + f.width - 2 : x, l, 2, r - l);
  } else {
    paint(cr, box, "swipe-fill", "second-background", l, y, r - l, f.height);
    paint(cr, box, "swipe-line", "focused2", l, has_class(bar, "bottom") ? y : y + f.height - 2, r - l, 2);
  }
  return FALSE;
}

static void show(Swipe *s, double at) {
  s->shown = at;
  /* Lights up when letting go would switch to it. */
  set_class(s->left, "landing", at <= -CANCEL);
  set_class(s->right, "landing", at >= CANCEL);
  if (s->box) gtk_widget_queue_draw(s->box);
}

/* Hand the highlight back to style.css. */
static void stop(Swipe *s) {
  if (s->tick && s->box) gtk_widget_remove_tick_callback(s->box, s->tick);
  s->tick = 0;
  s->settling = s->ours = FALSE;
  s->shown = 0;
  set_class(s->left, "landing", FALSE);
  set_class(s->right, "landing", FALSE);
  if (s->box) {
    set_class(s->box, "swiping", FALSE);
    gtk_widget_queue_draw(s->box);
  }
  keep(&s->from, NULL);
  keep(&s->left, NULL);
  keep(&s->right, NULL);
}

static gboolean on_tick(GtkWidget *box, GdkFrameClock *clock, gpointer data) {
  (void)clock;
  Swipe *s = data;
  double ms = (g_get_monotonic_time() - s->released) / 1000.0, t = CLAMP(ms / SETTLE_MS, 0, 1);
  if (ms >= HOLD_MS || !s->from) {
    s->tick = 0; /* returning REMOVE removes it */
    stop(s);
    return G_SOURCE_REMOVE;
  }
  if (s->goal > 0 && !s->right) { /* a new workspace: its number appears about now */
    GList *children = gtk_container_get_children(GTK_CONTAINER(box));
    for (GList *c = children; c; c = c->next)
      if (c->data != s->from && has_class(c->data, "active")) keep(&s->right, c->data);
    g_list_free(children);
  }
  show(s, s->start + (s->goal - s->start) * (1 - pow(1 - t, 3)));
  return G_SOURCE_CONTINUE;
}

/* --- the swipe ---------------------------------------------------------- */

static gboolean find_box(Swipe *s) {
  if (s->box) return TRUE;
  s->tick = 0;
  keep(&s->box, find(gtk_widget_get_toplevel(GTK_WIDGET(s->root))));
  if (s->box) s->draw_id = g_signal_connect(s->box, "draw", G_CALLBACK(on_draw), s);
  return s->box != NULL;
}

static gboolean is_upright(GtkWidget *box) {
  return gtk_orientable_get_orientation(GTK_ORIENTABLE(box)) == GTK_ORIENTATION_VERTICAL;
}

static gboolean prepare(Swipe *s) {
  stop(s);
  Workspace now[MAX_IDS], all[MAX_IDS];
  char *a = ask("activeworkspace"), *b = ask("workspaces");
  int found = parse(a, now), n = parse(b, all), at = -1, left = -1, right = -1;
  g_free(a);
  g_free(b);
  if (found != 1) return FALSE;
  for (int i = 0; i < n; i++) {
    if (all[i].id == now[0].id) at = i;
    else if (strcmp(all[i].monitor, now[0].monitor) != 0) continue;
    else if (at < 0) left = i;
    else if (right < 0) right = i;
  }
  /* The numbers are in the same order; if the count differs, leave the bar alone. */
  GPtrArray *buttons = g_ptr_array_new();
  GList *children = gtk_container_get_children(GTK_CONTAINER(s->box));
  for (GList *c = children; c; c = c->next)
    if (gtk_widget_get_visible(c->data)) g_ptr_array_add(buttons, c->data);
  g_list_free(children);
  gboolean good = at >= 0 && (int)buttons->len == n && has_class(buttons->pdata[at], "active");
  if (good) {
    keep(&s->from, buttons->pdata[at]);
    keep(&s->left, left < 0 ? NULL : buttons->pdata[left]);
    keep(&s->right, right < 0 ? NULL : buttons->pdata[right]);
    s->can_left = left >= 0;
    s->can_right = right >= 0 || now[0].windows > 0; /* else it would only make another empty one */
  }
  g_ptr_array_free(buttons, TRUE);
  return good;
}

static void swipe_begin(Swipe *s, int fingers) {
  s->fingers = fingers;
  s->decided = FALSE;
  s->total_x = s->total_y = s->delta = s->speed = 0;
  s->points = s->direction = 0;
}

static void swipe_update(Swipe *s, double dx, double dy) {
  if (s->fingers != FINGERS) return;
  if (!s->decided) {
    s->total_x += dx;
    s->total_y += dy;
    if (fabs(s->total_x) < 5 && fabs(s->total_y) < 5) return;
    s->decided = TRUE;
    if (!find_box(s)) return;
    /* On a bar at the side the workspaces are above each other (hyprland.lua does that). */
    s->upright = is_upright(s->box);
    if ((fabs(s->total_x) <= fabs(s->total_y)) != s->upright || !prepare(s)) return;
    s->ours = TRUE;
    set_class(s->box, "swiping", TRUE);
  }
  if (!s->ours || s->settling) return;
  if (!s->from || !has_class(s->from, "active")) { /* switched some other way meanwhile */
    stop(s);
    return;
  }
  double d = s->upright ? dy : dx;
  s->speed = (s->speed * s->points + fabs(d)) / (s->points + 1);
  s->points++;
  s->delta = CLAMP(s->delta - d, -DISTANCE, DISTANCE); /* fingers to the left, or up: the next one */
  if ((s->delta < 0 && !s->can_left) || (s->delta > 0 && !s->can_right)) {
    s->delta = 0;
  } else if (s->direction && s->direction != (s->delta < 0 ? -1 : 1)) {
    s->delta = 0;
  } else if (!s->direction && fabs(s->delta) > LOCK) {
    s->direction = s->delta < 0 ? -1 : 1;
  }
  show(s, s->delta / DISTANCE);
}

static void swipe_end(Swipe *s) {
  s->fingers = 0;
  if (!s->ours || s->settling) return;
  double way = fabs(s->delta);
  gboolean back = way < 2 || (way < DISTANCE * CANCEL && s->speed < FORCE_SPEED);
  if (!s->box) {
    stop(s);
    return;
  }
  s->settling = TRUE;
  s->start = s->shown;
  s->goal = back ? 0 : s->delta < 0 ? -1 : 1;
  s->released = g_get_monotonic_time();
  s->tick = gtk_widget_add_tick_callback(s->box, on_tick, s, NULL);
}

/* --- the touchpad ------------------------------------------------------- */

static int open_device(const char *path, int flags, void *data) {
  (void)data;
  int fd = open(path, (flags & ~O_ACCMODE) | O_RDONLY); /* it never writes to it */
  return fd < 0 ? -errno : fd;
}

static void close_device(int fd, void *data) {
  (void)data;
  close(fd);
}

static const struct libinput_interface interface = {open_device, close_device};

static gboolean connect_touchpad(gpointer data);

static void disconnect_touchpad(Swipe *s) {
  if (s->source) g_source_remove(s->source);
  s->source = 0;
  if (s->li) libinput_unref(s->li);
  s->li = NULL;
  s->touchpads = 0;
}

static gboolean lost_touchpad(gpointer data) {
  Swipe *s = data;
  disconnect_touchpad(s);
  s->retry = g_timeout_add_seconds(10, connect_touchpad, s);
  return G_SOURCE_REMOVE;
}

static gboolean on_input(gint fd, GIOCondition condition, gpointer data) {
  (void)fd;
  Swipe *s = data;
  gboolean lost = libinput_dispatch(s->li) != 0 || (condition & (G_IO_HUP | G_IO_ERR));
  struct libinput_event *e;
  while ((e = libinput_get_event(s->li))) {
    switch (libinput_event_get_type(e)) {
      case LIBINPUT_EVENT_GESTURE_SWIPE_BEGIN:
        swipe_begin(s, libinput_event_gesture_get_finger_count(libinput_event_get_gesture_event(e)));
        break;
      case LIBINPUT_EVENT_GESTURE_SWIPE_UPDATE: {
        struct libinput_event_gesture *g = libinput_event_get_gesture_event(e);
        swipe_update(s, libinput_event_gesture_get_dx(g), libinput_event_gesture_get_dy(g));
        break;
      }
      case LIBINPUT_EVENT_GESTURE_SWIPE_END:
        swipe_end(s);
        break;
      case LIBINPUT_EVENT_DEVICE_REMOVED:
        lost = lost || --s->touchpads <= 0;
        break;
      default:
        break;
    }
    libinput_event_destroy(e);
  }
  if (!lost) return G_SOURCE_CONTINUE;
  swipe_end(s);
  s->source = 0; /* returning REMOVE removes it */
  if (!s->retry) s->retry = g_idle_add(lost_touchpad, s);
  return G_SOURCE_REMOVE;
}

/* Tries again later if there is no touchpad, or no permission to read it. */
static gboolean connect_touchpad(gpointer data) {
  Swipe *s = data;
  struct udev *udev = udev_new();
  if (!udev) return G_SOURCE_CONTINUE;
  s->li = libinput_path_create_context(&interface, NULL);
  struct udev_enumerate *all = udev_enumerate_new(udev);
  udev_enumerate_add_match_subsystem(all, "input");
  udev_enumerate_add_match_property(all, "ID_INPUT_TOUCHPAD", "1");
  udev_enumerate_scan_devices(all);
  struct udev_list_entry *entry;
  udev_list_entry_foreach(entry, udev_enumerate_get_list_entry(all)) {
    struct udev_device *d = udev_device_new_from_syspath(udev, udev_list_entry_get_name(entry));
    const char *node = d ? udev_device_get_devnode(d) : NULL;
    if (s->li && node && strstr(node, "/event") && access(node, R_OK) == 0 && libinput_path_add_device(s->li, node)) s->touchpads++;
    if (d) udev_device_unref(d);
  }
  udev_enumerate_unref(all);
  udev_unref(udev);
  if (!s->touchpads) {
    disconnect_touchpad(s);
    if (!s->retry) s->retry = g_timeout_add_seconds(10, connect_touchpad, s);
    return G_SOURCE_CONTINUE;
  }
  s->source = g_unix_fd_add(libinput_get_fd(s->li), G_IO_IN | G_IO_HUP | G_IO_ERR, on_input, s);
  s->retry = 0; /* returning REMOVE removes it */
  return G_SOURCE_REMOVE;
}

#ifdef TEST /* swipes from a pipe instead: "b 3", "u dx dy", "e" */
static gboolean on_test(gint fd, GIOCondition condition, gpointer data) {
  (void)condition;
  static char kept[4096];
  static size_t have;
  ssize_t n = read(fd, kept + have, sizeof kept - 1 - have);
  if (n <= 0) return G_SOURCE_CONTINUE;
  kept[have += n] = 0;
  char *line = kept, *end;
  while ((end = strchr(line, '\n'))) {
    double x, y;
    *end = 0;
    if (*line == 'b') swipe_begin(data, atoi(line + 1));
    if (*line == 'u' && sscanf(line + 1, "%lf %lf", &x, &y) == 2) swipe_update(data, x, y);
    if (*line == 'e') swipe_end(data);
    line = end + 1;
  }
  have = strlen(line);
  memmove(kept, line, have + 1);
  return G_SOURCE_CONTINUE;
}
#endif

/* --- Waybar ------------------------------------------------------------- */

void *wbcffi_init(const wbcffi_init_info *info, const wbcffi_config_entry *config, size_t length) {
  (void)config, (void)length;
  Swipe *s = g_new0(Swipe, 1);
  s->root = info->get_root_widget(info->obj);
  gtk_widget_set_no_show_all(GTK_WIDGET(s->root), TRUE); /* it takes no room in the bar */
  gtk_widget_hide(GTK_WIDGET(s->root));
#ifdef TEST
  s->source = g_unix_fd_add(open(g_getenv("SWIPE_TEST"), O_RDWR | O_NONBLOCK | O_CLOEXEC), G_IO_IN, on_test, s);
#else
  connect_touchpad(s);
#endif
  s->icons = icons_new(s->root);
  return s;
}

void wbcffi_deinit(void *instance) {
  Swipe *s = instance;
  icons_free(s->icons);
  stop(s);
  if (s->box) g_signal_handler_disconnect(s->box, s->draw_id);
  keep(&s->box, NULL);
  if (s->retry) g_source_remove(s->retry);
  disconnect_touchpad(s);
  g_free(s);
}

void wbcffi_update(void *instance) { (void)instance; }
void wbcffi_refresh(void *instance, int signal) { (void)instance, (void)signal; }
void wbcffi_doaction(void *instance, const char *name) { (void)instance, (void)name; }
