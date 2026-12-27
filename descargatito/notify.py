"""Aviso de Windows cuando termina la cola."""
import ctypes


def notify(window, title, text):
    """Solo avisa si la ventana no está al frente."""
    form = window.native
    if ctypes.windll.user32.GetForegroundWindow() == form.Handle.ToInt64():
        return
    from System import Action
    from System.Windows.Forms import NotifyIcon, ToolTipIcon

    def show():
        icon = NotifyIcon()
        icon.Icon, icon.Text, icon.Visible = form.Icon, "Descargatito", True

        def close(*_):
            icon.Visible = False
            icon.Dispose()

        def focus(*_):
            window.restore()
            form.Activate()
            close()

        icon.BalloonTipClosed += close
        icon.BalloonTipClicked += focus
        icon.ShowBalloonTip(6000, title, text, getattr(ToolTipIcon, "None"))

    form.BeginInvoke(Action(show))
