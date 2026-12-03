import { Component, onWillDestroy, onWillStart, proxy, usePlugin, useProps } from "@odoo/owl";
import { BusPlugin } from "@bus/services/bus_plugin";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const REFRESH_MS = 10000;

export class KdsBoard extends Component {
    static template = "pos_cocina_comunidad.Board";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.bus = usePlugin(BusPlugin);
        const action = this.props.action;
        this.stationId = this.rememberStation(
            action.params?.station_id || action.context?.station_id
        );
        this.state = proxy({ board: null, now: Date.now(), offline: false, showTotals: true, sound: true });
        this.offset = 0;
        this.knownTickets = null;
        this.loading = false;
        this.reloadAgain = false;
        this.columns = [
            { key: "new", title: "Nuevos", button: "Preparar", target: "preparing", css: "primary" },
            { key: "preparing", title: "En preparación", button: "Listo", target: "ready", css: "warning" },
            { key: "ready", title: "Listos", button: "Entregado", target: "done", css: "success" },
        ];
        onWillStart(async () => {
            if (!this.stationId) {
                // Recarga de página sin estación: volver a la lista.
                this.action.doAction("pos_cocina_comunidad.action_pos_kds_screens", {
                    clearBreadcrumbs: true,
                });
                return;
            }
            await this.load();
        });
        const clock = setInterval(() => (this.state.now = Date.now()), 1000);
        const refresh = setInterval(() => this.load(), REFRESH_MS);
        onWillDestroy(() => {
            clearInterval(clock);
            clearInterval(refresh);
            this.unsubscribe?.();
            if (this.channel) {
                this.bus.deleteChannel(this.channel);
            }
            this.audio?.close();
        });
    }

    // Así la tableta de cocina vuelve a su estación al recargar la página.
    rememberStation(stationId) {
        try {
            if (stationId) {
                sessionStorage.setItem("pos_kds_station", stationId);
                return stationId;
            }
            return Number(sessionStorage.getItem("pos_kds_station")) || undefined;
        } catch {
            return stationId;
        }
    }

    async load() {
        if (!this.stationId) {
            return;
        }
        if (this.loading) {
            this.reloadAgain = true;
            return;
        }
        this.loading = true;
        try {
            const board = await this.orm.silent.call("pos.kds.station", "get_board", [[this.stationId]]);
            this.offset = this.parseDate(board.now) - Date.now();
            const ids = board.tickets.map((t) => t.id);
            if (this.knownTickets && ids.some((id) => !this.knownTickets.has(id))) {
                this.beep(board.station);
            }
            this.knownTickets = new Set([...(this.knownTickets || []), ...ids]);
            this.state.board = board;
            this.state.offline = false;
            if (!this.channel) {
                this.channel = board.channel;
                this.bus.addChannel(this.channel);
                this.unsubscribe = this.bus.subscribe(`${this.channel}-KDS_UPDATE`, () => this.load());
            }
        } catch (error) {
            console.warn("KDS: no se pudo actualizar", error);
            this.state.offline = true;
        } finally {
            this.loading = false;
        }
        if (this.reloadAgain) {
            this.reloadAgain = false;
            await this.load();
        }
    }

    beep(station) {
        if (!station.sound || !this.state.sound) {
            return;
        }
        try {
            this.audio ||= new AudioContext();
            this.audio.resume();
            for (const delay of [0, 0.25]) {
                const oscillator = this.audio.createOscillator();
                const gain = this.audio.createGain();
                oscillator.frequency.value = 880;
                gain.gain.value = 0.2;
                oscillator.connect(gain).connect(this.audio.destination);
                oscillator.start(this.audio.currentTime + delay);
                oscillator.stop(this.audio.currentTime + delay + 0.15);
            }
        } catch (error) {
            console.warn("KDS: sonido no disponible", error);
        }
    }

    parseDate(value) {
        return Date.parse(value.replace(" ", "T") + "Z");
    }

    seconds(ticket) {
        return Math.max(0, Math.floor((this.state.now + this.offset - this.parseDate(ticket.start)) / 1000));
    }

    elapsed(ticket) {
        const total = this.seconds(ticket);
        return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
    }

    urgency(ticket) {
        if (ticket.held || ticket.state === "ready") {
            return "";
        }
        const minutes = this.seconds(ticket) / 60;
        const { warn, late } = this.state.board.station;
        return minutes >= late ? "o_kds_late" : minutes >= warn ? "o_kds_warn" : "";
    }

    hour(value) {
        return new Date(this.parseDate(value)).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    }

    qty(value) {
        return Number(value.toFixed(3));
    }

    tickets(key) {
        return this.state.board.tickets.filter((t) => t.state === key);
    }

    async run(method, args) {
        try {
            const result = await this.orm.call("pos.kds.station", method, [[this.stationId], ...args]);
            await this.load();
            return result;
        } catch (error) {
            await this.load();
            this.notification.add(error.data?.message || "No se pudo guardar. Revise la conexión.", {
                type: "danger",
            });
        }
    }

    advance(ticket, target) {
        return this.run("advance_ticket", [ticket.id, target]);
    }

    toggleLine(line) {
        if (line.held) {
            return;
        }
        // Una línea totalmente anulada solo necesita confirmarse.
        const next = line.qty <= 0 ? "done" : { new: "preparing", preparing: "ready", ready: "new" }[line.state];
        return this.run("set_line_state", [line.id, next]);
    }

    async recall() {
        if ((await this.run("recall_last", [])) === false) {
            this.notification.add("No hay comandas entregadas para recuperar.");
        }
    }

    toggleSound() {
        this.state.sound = !this.state.sound;
        if (this.state.sound) {
            this.beep(this.state.board.station);
        }
    }

    fullscreen() {
        if (document.fullscreenElement) {
            document.exitFullscreen();
        } else {
            document.documentElement.requestFullscreen?.();
        }
    }

    back() {
        this.action.doAction("pos_cocina_comunidad.action_pos_kds_screens", { clearBreadcrumbs: true });
    }
}

registry.category("actions").add("pos_cocina_comunidad.board", KdsBoard);
