/* What swipe.c and icons.c both need: asking Hyprland, and finding the numbers in the bar. */
#pragma once
#include <gtk/gtk.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/un.h>
#include <unistd.h>

#define MAX_IDS 64

typedef struct Icons Icons;
Icons *icons_new(GtkContainer *root);
void icons_free(Icons *s);

/* --- Hyprland ----------------------------------------------------------- */

/* One of Hyprland's sockets, or -1. */
static inline int connect_to(const char *name, int flags) {
  const char *run = g_getenv("XDG_RUNTIME_DIR"), *sig = g_getenv("HYPRLAND_INSTANCE_SIGNATURE");
  struct sockaddr_un to = {.sun_family = AF_UNIX};
  if (!run || !sig || g_snprintf(to.sun_path, sizeof to.sun_path, "%s/hypr/%s/%s", run, sig, name) >= (int)sizeof to.sun_path)
    return -1;
  int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | flags, 0);
  if (fd >= 0 && connect(fd, (struct sockaddr *)&to, sizeof to) != 0) {
    close(fd);
    return -1;
  }
  return fd;
}

static inline char *ask(const char *what) {
  int fd = connect_to(".socket.sock", 0);
  if (fd < 0) return NULL;
  struct timeval wait = {.tv_usec = 50000};
  setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &wait, sizeof wait);
  setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &wait, sizeof wait);
  GString *answer = g_string_new(NULL);
  if (write(fd, what, strlen(what)) > 0) {
    char part[4096];
    ssize_t n;
    while ((n = read(fd, part, sizeof part)) > 0 && answer->len < 1 << 20) g_string_append_len(answer, part, n);
  }
  close(fd);
  return g_string_free(answer, FALSE);
}

typedef struct {
  int id, windows;
  char monitor[64];
} Workspace;

static inline int by_id(const void *a, const void *b) { return ((const Workspace *)a)->id - ((const Workspace *)b)->id; }

/* The normal workspaces in an answer, sorted by number. */
static inline int parse(const char *text, Workspace *found) {
  int n = 0;
  char **lines = g_strsplit(text ? text : "", "\n", -1);
  for (char **l = lines; *l; l++) {
    int id;
    if (g_str_has_prefix(*l, "workspace ID ") ? sscanf(*l, "workspace ID %d", &id) == 1 : sscanf(*l, "workspace %d (", &id) == 1) {
      const char *on = g_strrstr(*l, ") on monitor ");
      if (id <= 0 || !on || n == MAX_IDS) continue;
      found[n] = (Workspace){.id = id};
      g_strlcpy(found[n].monitor, on + strlen(") on monitor "), sizeof found[n].monitor);
      n++;
    } else if (n && g_str_has_prefix(*l, "\twindows: ")) {
      found[n - 1].windows = atoi(*l + strlen("\twindows: "));
    }
  }
  g_strfreev(lines);
  qsort(found, n, sizeof *found, by_id);
  return n;
}

/* --- the numbers in the bar --------------------------------------------- */

static inline void keep(GtkWidget **place, GtkWidget *w) {
  if (*place) g_object_remove_weak_pointer(G_OBJECT(*place), (gpointer *)place);
  *place = w;
  if (w) g_object_add_weak_pointer(G_OBJECT(w), (gpointer *)place);
}

static inline gboolean has_class(GtkWidget *w, const char *name) {
  return gtk_style_context_has_class(gtk_widget_get_style_context(w), name);
}

static inline void set_class(GtkWidget *w, const char *name, gboolean on) {
  if (!w || has_class(w, name) == on) return;
  GtkStyleContext *style = gtk_widget_get_style_context(w);
  (on ? gtk_style_context_add_class : gtk_style_context_remove_class)(style, name);
}

/* The innermost box called workspaces: a group in the config can have the same name. */
static inline GtkWidget *find(GtkWidget *w) {
  if (!GTK_IS_CONTAINER(w)) return NULL;
  GtkWidget *found = NULL;
  GList *children = gtk_container_get_children(GTK_CONTAINER(w));
  for (GList *c = children; c && !found; c = c->next) found = find(c->data);
  g_list_free(children);
  if (!found && GTK_IS_BOX(w) && g_strcmp0(gtk_widget_get_name(w), "workspaces") == 0) return w;
  return found;
}
