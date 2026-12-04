// Shares the pointer position with SurMuy over D-Bus, because Wayland
// hides it from apps while the pointer is outside their own windows.
// It also takes SurMuy's screenshots inside the shell, which skips the
// screenshot portal's screen flash and shutter sound.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

Gio._promisify(Shell.Screenshot.prototype, 'screenshot');

const INTERFACE = `
<node>
  <interface name="app.surmuy.Pointer">
    <method name="Get">
      <arg type="i" name="x" direction="out"/>
      <arg type="i" name="y" direction="out"/>
    </method>
    <method name="Screenshot">
      <arg type="s" name="path" direction="out"/>
    </method>
  </interface>
</node>`;

// Only SurMuy's own processes may take a screenshot through this extension.
const SURMUY_SCRIPTS = ['screen_chat.py', 'read_screen.py', 'reader_daemon.py'];

function callerIsSurMuy(sender) {
    try {
        const reply = Gio.DBus.session.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
            'org.freedesktop.DBus', 'GetConnectionUnixProcessID', new GLib.Variant('(s)', [sender]),
            new GLib.VariantType('(u)'), Gio.DBusCallFlags.NONE, 1000, null);
        const [pid] = reply.deepUnpack();
        const [, bytes] = GLib.file_get_contents(`/proc/${pid}/cmdline`);
        const args = new TextDecoder().decode(bytes).split('\0');
        return args.some(arg => SURMUY_SCRIPTS.some(script => arg.endsWith(`/${script}`) || arg === script));
    } catch (e) {
        return false;
    }
}

export default class SurMuyPointer extends Extension {
    enable() {
        this._object = Gio.DBusExportedObject.wrapJSObject(INTERFACE, this);
        this._object.export(Gio.DBus.session, '/app/surmuy/Pointer');
    }

    disable() {
        this._object.unexport();
        this._object = null;
    }

    Get() {
        const [x, y] = global.get_pointer();
        return [x, y];
    }

    async ScreenshotAsync(params, invocation) {
        if (!callerIsSurMuy(invocation.get_sender())) {
            invocation.return_dbus_error('org.freedesktop.DBus.Error.AccessDenied',
                'Only SurMuy may take screenshots through this extension.');
            return;
        }
        const folder = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'surmuy']);
        const path = GLib.build_filenamev([folder, `capture-${GLib.uuid_string_random()}.png`]);
        try {
            GLib.mkdir_with_parents(folder, 0o700);
            const stream = Gio.File.new_for_path(path).replace(null, false,
                Gio.FileCreateFlags.PRIVATE | Gio.FileCreateFlags.REPLACE_DESTINATION, null);
            try {
                await new Shell.Screenshot().screenshot(false, stream);
            } finally {
                stream.close(null);
            }
            invocation.return_value(new GLib.Variant('(s)', [path]));
        } catch (e) {
            invocation.return_dbus_error('org.freedesktop.DBus.Error.Failed', e.message);
        }
    }
}
