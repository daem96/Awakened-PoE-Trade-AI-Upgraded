/* Native GTK4 event signal bridge, scoped strictly to this overlay window. */
#include <gtk/gtk.h>
typedef int (*MouseCallback)(int type, unsigned int button, double x, double y, unsigned int state);
static gboolean dispatch(GtkEventControllerLegacy *controller, GdkEvent *event, gpointer data) {
    (void)controller;
    if (!event || !data) return FALSE;
    GdkEventType type=gdk_event_get_event_type(event);
    if (type!=GDK_BUTTON_PRESS && type!=GDK_BUTTON_RELEASE && type!=GDK_MOTION_NOTIFY) return FALSE;
    double x=0,y=0;
    if (!gdk_event_get_position(event,&x,&y)) return FALSE;
    guint button=(type==GDK_BUTTON_PRESS || type==GDK_BUTTON_RELEASE)?gdk_button_event_get_button(event):0;
    if (type!=GDK_MOTION_NOTIFY && button!=1) return FALSE;
    MouseCallback callback=(MouseCallback)data;
    return callback((int)type,button,x,y,(unsigned int)gdk_event_get_modifier_state(event)) ? TRUE : FALSE;
}
void agir_attach_mouse_capture(GtkWidget *widget, MouseCallback callback) {
    GtkEventController *controller=gtk_event_controller_legacy_new();
    gtk_event_controller_set_propagation_phase(controller,GTK_PHASE_CAPTURE);
    g_signal_connect(controller,"event",G_CALLBACK(dispatch),(gpointer)callback);
    gtk_widget_add_controller(widget,controller);
}
