/* Draws app icons in place of the workspace numbers: the icon of the app used last in that
 * workspace, and a small count when it has more than one window. An empty workspace keeps its
 * number, and so does everything if something goes wrong here. Sizes and fading are in style.css.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <gio/gdesktopappinfo.h>
#include <glib-unix.h>
#include <json-glib/json-glib.h>

#include "bar.h"

#define SIZE 16
#define SOON_MS 20   /* several events come together */
#define AGAIN_MS 80  /* Waybar hasn't caught up with Hyprland yet */
#define TRIES 25

typedef struct {
  GtkWidget *button, *label; /* set to NULL by GTK when they go away */
  gulong draw_id;
  char *app;
  int windows;
  Icons *owner;
} Mark;

struct Icons {
  GtkContainer *root;
  GtkWidget *box;
  gulong added, removed, themed, installed;
  GPtrArray *marks;
  GHashTable *pictures; /* "scale app" to a cairo surface */
  GAppInfoMonitor *apps;
  GString *events;
  guint source, wait;
  int fd, tries;
  gboolean nameless; /* some apps only say what they are after their window opened */
};

/* --- which icon --------------------------------------------------------- */

static gboolean same(const char *a, const char *b) { return a && b && g_ascii_strcasecmp(a, b) == 0; }

/* How well an app fits a window's class: 3 best, 0 not at all. */
static int fits(GAppInfo *app, const char *class) {
  if (same(g_desktop_app_info_get_startup_wm_class(G_DESKTOP_APP_INFO(app)), class)) return 3;
  char *id = g_strdup(g_app_info_get_id(app) ? g_app_info_get_id(app) : "");
  if (g_str_has_suffix(id, ".desktop")) id[strlen(id) - strlen(".desktop")] = 0;
  const char *dot = strrchr(id, '.'), *program = g_app_info_get_executable(app);
  char *base = program ? g_path_get_basename(program) : NULL;
  int fit = same(id, class) || (dot && same(dot + 1, class)) ? 2 : same(base, class) ? 1 : 0;
  g_free(base);
  g_free(id);
  return fit;
}

static GIcon *icon_of(const char *class) {
  if (g_str_has_prefix(class, "steam_app_")) {
    char *name = g_strconcat("steam_icon_", class + strlen("steam_app_"), NULL);
    GIcon *icon = g_themed_icon_new(name);
    g_free(name);
    return icon;
  }
  GIcon *icon = NULL;
  char *id = g_strconcat(class, ".desktop", NULL);
  GDesktopAppInfo *exact = *class ? g_desktop_app_info_new(id) : NULL;
  g_free(id);
  if (exact) {
    if (g_app_info_get_icon(G_APP_INFO(exact))) icon = g_object_ref(g_app_info_get_icon(G_APP_INFO(exact)));
    g_object_unref(exact);
  }
  if (icon || !*class) return icon;
  int best = 0;
  GList *all = g_app_info_get_all();
  for (GList *a = all; a; a = a->next) {
    /* Of two that fit as well, the one that is in the launcher. */
    int fit = fits(a->data, class) * 2;
    if (fit && g_app_info_should_show(a->data)) fit++;
    if (fit <= best || !g_app_info_get_icon(a->data)) continue;
    best = fit;
    g_set_object(&icon, g_app_info_get_icon(a->data));
  }
  g_list_free_full(all, g_object_unref);
  if (icon) return icon;
  char *lower = g_ascii_strdown(class, -1);
  icon = g_themed_icon_new(lower);
  g_free(lower);
  return icon;
}

static cairo_surface_t *load(GIcon *icon, int scale, GdkWindow *window) {
  GtkIconInfo *info = icon ? gtk_icon_theme_lookup_by_gicon_for_scale(gtk_icon_theme_get_default(), icon, SIZE, scale, GTK_ICON_LOOKUP_FORCE_SIZE) : NULL;
  cairo_surface_t *picture = info ? gtk_icon_info_load_surface(info, window, NULL) : NULL;
  if (info) g_object_unref(info);
  return picture;
}

static cairo_surface_t *picture_of(Icons *s, const char *app, GtkWidget *w) {
  int scale = gtk_widget_get_scale_factor(w);
  char *key = g_strdup_printf("%d %s", scale, app);
  cairo_surface_t *picture = g_hash_table_lookup(s->pictures, key);
  if (picture) {
    g_free(key);
    return picture;
  }
  GIcon *icon = icon_of(app);
  picture = load(icon, scale, gtk_widget_get_window(w));
  if (!picture) {
    GIcon *plain = g_themed_icon_new("application-x-executable");
    picture = load(plain, scale, gtk_widget_get_window(w));
    g_object_unref(plain);
  }
  if (icon) g_object_unref(icon);
  if (picture) g_hash_table_insert(s->pictures, key, picture);
  else g_free(key);
  return picture;
}

/* --- drawing ------------------------------------------------------------ */

static void color(cairo_t *cr, GtkWidget *w, const char *name) {
  GdkRGBA c = {1, 1, 1, 1};
  gtk_style_context_lookup_color(gtk_widget_get_style_context(w), name, &c);
  c.alpha = 1;
  gdk_cairo_set_source_rgba(cr, &c);
}

static gboolean on_draw(GtkWidget *label, cairo_t *cr, gpointer data) {
  Mark *m = data;
  cairo_surface_t *picture = m->windows ? picture_of(m->owner, m->app, label) : NULL;
  if (!picture) return FALSE; /* the number */
  int x = (gtk_widget_get_allocated_width(label) - SIZE) / 2, y = (gtk_widget_get_allocated_height(label) - SIZE) / 2;
  cairo_set_source_surface(cr, picture, x, y);
  cairo_paint(cr);
  if (m->windows < 2) return TRUE;

  char text[8];
  g_snprintf(text, sizeof text, m->windows > 9 ? "9+" : "%d", m->windows);
  PangoLayout *layout = gtk_widget_create_pango_layout(label, text);
  PangoFontDescription *font = pango_font_description_copy(pango_context_get_font_description(pango_layout_get_context(layout)));
  pango_font_description_set_absolute_size(font, (m->windows > 9 ? 8 : 10) * PANGO_SCALE);
  pango_font_description_set_family(font, "Iosevka Nerd Font"); /* a theme can have wide numbers */
  pango_font_description_set_weight(font, PANGO_WEIGHT_BOLD);
  pango_layout_set_font_description(layout, font);
  pango_font_description_free(font);
  PangoRectangle ink;
  pango_layout_get_pixel_extents(layout, &ink, NULL);
  int width = MAX(ink.width + 4, 9), height = ink.height + 3;
  int left = x + SIZE + 2 - width, top = y + SIZE + 1 - height;
  color(cr, label, "background");
  cairo_rectangle(cr, left, top, width, height);
  cairo_fill(cr);
  color(cr, label, "text");
  cairo_move_to(cr, left + (width - ink.width) / 2.0 - ink.x, top + (height - ink.height) / 2.0 - ink.y);
  pango_cairo_show_layout(cr, layout);
  g_object_unref(layout);
  return TRUE;
}

/* --- the numbers -------------------------------------------------------- */

static GtkWidget *label_in(GtkWidget *w) {
  if (GTK_IS_LABEL(w)) return w;
  if (!GTK_IS_CONTAINER(w)) return NULL;
  GtkWidget *found = NULL;
  GList *children = gtk_container_get_children(GTK_CONTAINER(w));
  for (GList *c = children; c && !found; c = c->next) found = label_in(c->data);
  g_list_free(children);
  return found;
}

static void mark_free(gpointer data) {
  Mark *m = data;
  if (m->label) {
    g_signal_handler_disconnect(m->label, m->draw_id);
    gtk_widget_queue_draw(m->label);
  }
  set_class(m->button, "app", FALSE);
  keep(&m->label, NULL);
  keep(&m->button, NULL);
  g_free(m->app);
  g_free(m);
}

static void mark(Icons *s, GtkWidget *button, const char *app, int windows) {
  Mark *m = NULL;
  for (guint i = 0; i < s->marks->len && !m; i++)
    if (((Mark *)s->marks->pdata[i])->button == button) m = s->marks->pdata[i];
  if (!windows) {
    if (m) g_ptr_array_remove(s->marks, m);
    return;
  }
  if (!m) {
    GtkWidget *label = label_in(button);
    if (!label) return;
    m = g_new0(Mark, 1);
    m->owner = s;
    keep(&m->button, button);
    keep(&m->label, label);
    m->draw_id = g_signal_connect(label, "draw", G_CALLBACK(on_draw), m);
    g_ptr_array_add(s->marks, m);
    set_class(button, "app", TRUE);
  }
  if (m->windows == windows && g_strcmp0(m->app, app) == 0) return;
  g_free(m->app);
  m->app = g_strdup(app);
  m->windows = windows;
  if (m->label) gtk_widget_queue_draw(m->label);
}

typedef struct {
  const char *app;
  gint64 used; /* 0 is the window in use now, 1 the one before it... */
  int windows;
} Content;

/* What is in each of the workspaces. FALSE if Hyprland's answer makes no sense. */
static gboolean count(Icons *s, JsonParser *parser, const Workspace *all, int n, Content *in) {
  char *text = ask("j/clients");
  gboolean good = text && json_parser_load_from_data(parser, text, -1, NULL);
  g_free(text);
  JsonNode *top = good ? json_parser_get_root(parser) : NULL;
  if (!top || !JSON_NODE_HOLDS_ARRAY(top)) return FALSE;
  s->nameless = FALSE;
  JsonArray *windows = json_node_get_array(top);
  for (guint i = 0; i < json_array_get_length(windows); i++) {
    JsonNode *node = json_array_get_element(windows, i);
    if (!JSON_NODE_HOLDS_OBJECT(node)) continue;
    JsonObject *w = json_node_get_object(node);
    JsonNode *place = json_object_get_member(w, "workspace");
    if (!place || !JSON_NODE_HOLDS_OBJECT(place) || !json_object_get_boolean_member_with_default(w, "mapped", TRUE)) continue;
    gint64 id = json_object_get_int_member_with_default(json_node_get_object(place), "id", 0);
    const char *app = json_object_get_string_member_with_default(w, "class", "");
    if (!app || !*app) app = json_object_get_string_member_with_default(w, "initialClass", "");
    if (!app || !*app) s->nameless = TRUE;
    gint64 used = json_object_get_int_member_with_default(w, "focusHistoryID", G_MAXINT);
    if (used < 0) used = G_MAXINT;
    for (int k = 0; k < n; k++) {
      if (all[k].id != id) continue;
      if (!in[k].windows++ || used < in[k].used) {
        in[k].app = app ? app : "";
        in[k].used = used;
      }
    }
  }
  return TRUE;
}

static gboolean update(Icons *s) {
  for (guint i = s->marks->len; i-- > 0;) /* those that Waybar took away */
    if (!((Mark *)s->marks->pdata[i])->button) g_ptr_array_remove_index(s->marks, i);
  Workspace all[MAX_IDS];
  char *text = ask("workspaces");
  int n = parse(text, all);
  g_free(text);
  GPtrArray *buttons = g_ptr_array_new();
  GList *children = gtk_container_get_children(GTK_CONTAINER(s->box));
  for (GList *c = children; c; c = c->next)
    if (gtk_widget_get_visible(c->data)) g_ptr_array_add(buttons, c->data);
  g_list_free(children);
  /* The numbers are in the same order. Where one can be read, it has to be the right one. */
  gboolean good = n > 0 && (int)buttons->len == n;
  for (int i = 0; good && i < n; i++) {
    GtkWidget *label = label_in(buttons->pdata[i]);
    const char *number = label ? gtk_label_get_text(GTK_LABEL(label)) : "";
    if (g_ascii_isdigit(*number) && atoi(number) != all[i].id) good = FALSE;
  }
  Content in[MAX_IDS] = {0};
  JsonParser *parser = json_parser_new();
  good = good && count(s, parser, all, n, in);
  for (int i = 0; good && i < n; i++) mark(s, buttons->pdata[i], in[i].app, in[i].windows);
  g_object_unref(parser);
  g_ptr_array_free(buttons, TRUE);
  return good;
}

static void later(Icons *s, int ms);

static void on_buttons(GtkContainer *box, GtkWidget *button, gpointer data) {
  (void)box, (void)button;
  later(data, SOON_MS);
}

static gboolean refresh(gpointer data) {
  Icons *s = data;
  s->wait = 0; /* returning REMOVE removes it */
  if (!s->box) {
    keep(&s->box, find(gtk_widget_get_toplevel(GTK_WIDGET(s->root))));
    if (s->box) {
      s->added = g_signal_connect(s->box, "add", G_CALLBACK(on_buttons), s);
      s->removed = g_signal_connect(s->box, "remove", G_CALLBACK(on_buttons), s);
    }
  }
  if (s->box && update(s)) return G_SOURCE_REMOVE;
  if (s->tries-- > 0) s->wait = g_timeout_add(AGAIN_MS, refresh, s);
  else g_ptr_array_set_size(s->marks, 0); /* rather the numbers than wrong icons */
  return G_SOURCE_REMOVE;
}

static void later(Icons *s, int ms) {
  s->tries = TRIES;
  if (!s->wait) s->wait = g_timeout_add(ms, refresh, s);
}

/* --- news from Hyprland ------------------------------------------------- */

static gboolean matters(Icons *s, const char *line) {
  static const char *const names[] = {"openwindow>>", "closewindow>>", "movewindowv2>>", "activewindowv2>>", "createworkspacev2>>",
                                      "destroyworkspacev2>>", "moveworkspacev2>>", "renameworkspace>>", "configreloaded>>", NULL};
  for (int i = 0; names[i]; i++)
    if (g_str_has_prefix(line, names[i])) return TRUE;
  return s->nameless && g_str_has_prefix(line, "windowtitlev2>>");
}

static gboolean on_event(gint fd, GIOCondition condition, gpointer data) {
  (void)condition;
  Icons *s = data;
  char part[4096];
  ssize_t n = read(fd, part, sizeof part);
  if (n < 0 && (errno == EAGAIN || errno == EINTR)) return G_SOURCE_CONTINUE;
  if (n <= 0) { /* Hyprland is gone */
    close(fd);
    s->source = 0;
    return G_SOURCE_REMOVE;
  }
  g_string_append_len(s->events, part, n);
  char *end;
  while ((end = memchr(s->events->str, '\n', s->events->len))) {
    *end = 0;
    if (matters(s, s->events->str)) later(s, SOON_MS);
    g_string_erase(s->events, 0, end - s->events->str + 1);
  }
  return G_SOURCE_CONTINUE;
}

static void on_changed(gpointer object, gpointer data) { /* other icons, or other apps */
  (void)object;
  Icons *s = data;
  g_hash_table_remove_all(s->pictures);
  if (s->box) gtk_widget_queue_draw(s->box);
}

Icons *icons_new(GtkContainer *root) {
  Icons *s = g_new0(Icons, 1);
  s->root = root;
  s->marks = g_ptr_array_new_with_free_func(mark_free);
  s->pictures = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, (GDestroyNotify)cairo_surface_destroy);
  s->events = g_string_new(NULL);
  s->themed = g_signal_connect(gtk_icon_theme_get_default(), "changed", G_CALLBACK(on_changed), s);
  s->apps = g_app_info_monitor_get();
  s->installed = g_signal_connect(s->apps, "changed", G_CALLBACK(on_changed), s);

  int fd = connect_to(".socket2.sock", SOCK_NONBLOCK);
  if (fd >= 0) {
    s->source = g_unix_fd_add_full(G_PRIORITY_DEFAULT, fd, G_IO_IN | G_IO_HUP | G_IO_ERR, on_event, s, NULL);
    s->fd = fd;
    later(s, SOON_MS);
  }
  return s;
}

void icons_free(Icons *s) {
  if (s->source) {
    g_source_remove(s->source);
    close(s->fd);
  }
  if (s->wait) g_source_remove(s->wait);
  if (s->box) {
    g_signal_handler_disconnect(s->box, s->added);
    g_signal_handler_disconnect(s->box, s->removed);
  }
  keep(&s->box, NULL);
  g_signal_handler_disconnect(gtk_icon_theme_get_default(), s->themed);
  g_signal_handler_disconnect(s->apps, s->installed);
  g_object_unref(s->apps);
  g_ptr_array_free(s->marks, TRUE);
  g_hash_table_destroy(s->pictures);
  g_string_free(s->events, TRUE);
  g_free(s);
}
