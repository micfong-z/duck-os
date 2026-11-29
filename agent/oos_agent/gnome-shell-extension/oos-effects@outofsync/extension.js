// Out of Sync: the two things the agent cannot do to GNOME Shell from outside it.
//
//   ColorSwap(turns, ttl_ms)  rotate the red, green and blue channels of everything the shell
//                             draws (1: GBR, 2: BRG, 0: off), as effects/color.py's picom shader
//                             does on XFCE
//   HideClock(hide, ttl_ms)   hide the top bar's clock (effects/clocks.py)
//   State()                   what is on now, as JSON
//
// The agent calls these on the shell's own session-bus connection:
//   gdbus call --session --dest org.gnome.Shell --object-path /org/outofsync/Effects \
//     --method org.outofsync.Effects.ColorSwap 1 6000
//
// Each change is a lease: it is undone by itself ttl_ms later unless the agent asks again, so an
// agent that dies (or a machine that loses it) never leaves the screen recoloured or the clock
// hidden. Nothing is written anywhere: disabling the extension, or restarting the shell, puts
// everything back.
import Cogl from 'gi://Cogl';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const PATH = '/org/outofsync/Effects';
const IFACE = `<node>
  <interface name="org.outofsync.Effects">
    <method name="ColorSwap">
      <arg type="i" name="turns" direction="in"/>
      <arg type="u" name="ttl_ms" direction="in"/>
      <arg type="b" name="on" direction="out"/>
    </method>
    <method name="HideClock">
      <arg type="b" name="hide" direction="in"/>
      <arg type="u" name="ttl_ms" direction="in"/>
      <arg type="b" name="hidden" direction="out"/>
    </method>
    <method name="State">
      <arg type="s" name="json" direction="out"/>
    </method>
  </interface>
</node>`;
const ORDER = {1: 'gbr', 2: 'brg'};
const MAX_TTL_MS = 120000;

// One class per channel order: Shell.GLSLEffect builds its pipeline once per class.
function swapClass(order) {
    return GObject.registerClass({GTypeName: `OosColorSwap_${order}`},
        class extends Shell.GLSLEffect {
            vfunc_build_pipeline() {
                this.add_glsl_snippet(Cogl.SnippetHook.FRAGMENT, '',
                    `cogl_color_out = vec4(cogl_color_out.${order}, cogl_color_out.a);`, false);
            }
        });
}

// Registered once for the shell's life: a GType name cannot be registered twice, and the
// extension may be disabled and enabled again.
const CLASSES = {};

export default class OosEffects extends Extension {
    enable() {
        this._effect = null;
        this._turns = 0;
        this._clockHidden = false;
        this._timers = {};
        this._unredirectOff = false;
        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, this);
        this._dbus.export(Gio.DBus.session, PATH);
    }

    disable() {
        if (this._dbus) {
            this._dbus.unexport();
            this._dbus = null;
        }
        for (const key of Object.keys(this._timers ?? {}))
            this._disarm(key);
        this._setSwap(0);
        this._setClock(false);
    }

    // --- leases ---------------------------------------------------------------------------

    _disarm(key) {
        if (this._timers[key]) {
            GLib.source_remove(this._timers[key]);
            delete this._timers[key];
        }
    }

    _arm(key, ttlMs, undo) {
        this._disarm(key);
        const ms = Math.max(250, Math.min(ttlMs || MAX_TTL_MS, MAX_TTL_MS));
        this._timers[key] = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
            delete this._timers[key];
            try {
                undo();
            } catch (e) {
                console.error(`oos-effects: undoing ${key} failed: ${e}`);
            }
            return GLib.SOURCE_REMOVE;
        });
    }

    // --- the colour swap --------------------------------------------------------------------

    _unredirect(off) {
        // A full-screen window normally bypasses the compositor, and so the shader: not while on.
        if (off === this._unredirectOff)
            return;
        try {
            if (global.compositor?.disable_unredirect) {
                if (off)
                    global.compositor.disable_unredirect();
                else
                    global.compositor.enable_unredirect();
            } else if (off) {
                Meta.disable_unredirect_for_display(global.display);
            } else {
                Meta.enable_unredirect_for_display(global.display);
            }
            this._unredirectOff = off;
        } catch (e) {
            console.warn(`oos-effects: cannot change unredirection: ${e}`);
        }
    }

    _setSwap(turns) {
        if (turns === this._turns)
            return;
        if (this._effect) {
            Main.uiGroup.remove_effect(this._effect);
            this._effect = null;
        }
        this._turns = 0;
        if (ORDER[turns]) {
            const order = ORDER[turns];
            CLASSES[order] ??= swapClass(order);
            this._effect = new CLASSES[order]();
            Main.uiGroup.add_effect_with_name('oos-color-swap', this._effect);
            this._turns = turns;
        }
        this._unredirect(this._turns !== 0);
        Main.uiGroup.queue_redraw();
    }

    ColorSwap(turns, ttlMs) {
        if (turns !== 0 && !ORDER[turns])
            throw new Error(`turns must be 0, 1 or 2, not ${turns}`);
        this._setSwap(turns);
        if (this._turns)
            this._arm('color', ttlMs, () => this._setSwap(0));
        else
            this._disarm('color');
        return this._turns !== 0;
    }

    // --- the clock ------------------------------------------------------------------------

    _setClock(hidden) {
        if (hidden === this._clockHidden)
            return;
        const menu = Main.panel.statusArea.dateMenu;
        if (!menu)
            return;
        if (hidden) {
            menu.menu?.close();
            menu.container.hide();
        } else {
            menu.container.show();
        }
        this._clockHidden = hidden;
    }

    HideClock(hide, ttlMs) {
        this._setClock(hide);
        if (this._clockHidden)
            this._arm('clock', ttlMs, () => this._setClock(false));
        else
            this._disarm('clock');
        return this._clockHidden;
    }

    State() {
        return JSON.stringify({
            version: 1,
            color_turns: this._turns,
            clock_hidden: this._clockHidden,
            has_clock: !!Main.panel.statusArea.dateMenu,
        });
    }
}
