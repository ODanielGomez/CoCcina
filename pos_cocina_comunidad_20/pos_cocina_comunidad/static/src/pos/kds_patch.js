import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { PosConfig } from "@point_of_sale/app/models/pos_config";
import { PosStore } from "@point_of_sale/app/services/pos_store";

patch(PosConfig.prototype, {
    get kdsCategories() {
        return new Set(this.raw.kds_category_ids_json || []);
    },
    // Sin esto, en Community solo las categorías con impresora habilitan "Enviar".
    get preparationCategories() {
        return new Set([...super.preparationCategories, ...this.kdsCategories]);
    },
});

patch(PosStore.prototype, {
    async initServerData() {
        const result = await super.initServerData(...arguments);
        this.data.connectWebSocket("KDS_READY", ({ label, station }) => {
            this.notification.add(_t("%(label)s: listo en %(station)s", { label, station }), {
                type: "success",
                sticky: true,
            });
        });
        return result;
    },
    updateLastOrderChangeIfNoDevice(order, opts = {}) {
        super.updateLastOrderChangeIfNoDevice(order, opts);
        // Con impresoras configuradas: si el cambio es solo de categorías que
        // ninguna impresora atiende, igual debe llegar a la pantalla.
        const printers = this.config.printerCategories;
        if (opts.byPassPrint || !printers.size || !this.config.kdsCategories.size) {
            return;
        }
        const changes = order.preparationChanges;
        const lines = [...changes.addedQuantity, ...changes.removedQuantity];
        const needsPrinter = lines.some((change) => {
            const line = change.line.pos_order_line_id || change.line;
            return line.product_id.parentPosCategIds.some((id) => printers.has(id));
        });
        if (lines.length && !needsPrinter) {
            order.updateLastOrderChange(opts);
        }
    },
    async onPrepLinesSynced(prepLinePairs) {
        await super.onPrepLinesSynced(...arguments);
        if (prepLinePairs.length) {
            await this.data.call("pos.kds.status", "transfer_from_pos", [prepLinePairs]);
        }
    },
});
