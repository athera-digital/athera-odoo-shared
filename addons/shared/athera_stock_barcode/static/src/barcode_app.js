import { _t } from "@web/core/l10n/translation";
import { Component, onWillStart, proxy, signal, usePlugin, useProps } from "@odoo/owl";
import { BarcodePlugin } from "@barcodes/barcode_plugin";
import { scanBarcode } from "@web/core/barcode/barcode_dialog";
import { isBarcodeScannerSupported } from "@web/core/barcode/barcode_video_scanner";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { url } from "@web/core/utils/urls";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const DOC_MODELS = { picking: "stock.picking", batch: "stock.picking.batch" };

export class AtheraBarcodeApp extends Component {
    static template = "athera_stock_barcode.App";

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.cameraSupported = isBarcodeScannerSupported();
        this.state = proxy({
            screen: "main",
            main: null,
            typeList: null,
            batches: null,
            doc: null,
            count: null,
            docId: null,
            ctx: {},
            message: null,
            editId: null,
        });
        this.manual = signal("");
        this.editQty = signal("");
        this.barcode = usePlugin(BarcodePlugin);
        useBus(this.barcode.bus, "barcode_scanned", (ev) => this.onScan(ev.detail.barcode));
        onWillStart(async () => {
            const ext = new Audio().canPlayType("audio/ogg") ? "ogg" : "mp3";
            this.errorSound = new Audio(url(`/barcodes/static/src/audio/error.${ext}`));
            const params = this.props.action.params || {};
            await this.open(params.screen || "main", params);
        });
    }

    // ---------------------------------------------------------------- navigation
    async open(screen, params = {}) {
        this.state.message = null;
        this.state.ctx = {};
        this.state.editId = null;
        if (screen === "main") {
            this.state.main = await this.orm.call("athera.barcode", "get_main_data", []);
        } else if (screen === "type") {
            this.state.typeList = await this.orm.call("athera.barcode", "get_type_pickings", [params.type_id]);
        } else if (screen === "batches") {
            this.state.batches = await this.orm.call("athera.barcode", "get_batches", []);
        } else if (screen === "picking" || screen === "batch") {
            this.state.docId = params.id;
            this.state.doc = await this.orm.call(DOC_MODELS[screen], "athera_barcode_data", [[params.id]]);
        } else if (screen === "count") {
            if (params.location_id) {
                this.state.ctx = { location_id: params.location_id };
            }
            this.state.count = await this.orm.call("stock.quant", "athera_barcode_count_data", [this.state.ctx]);
        }
        this.state.screen = screen;
    }

    async reload() {
        const screen = this.state.screen;
        if (DOC_MODELS[screen]) {
            this.state.doc = await this.orm.call(DOC_MODELS[screen], "athera_barcode_data", [[this.state.docId]]);
        } else if (screen === "count") {
            this.state.count = await this.orm.call("stock.quant", "athera_barcode_count_data", [this.state.ctx]);
        }
    }

    goMain() {
        return this.open("main");
    }

    exit() {
        this.action.doAction("stock.stock_picking_type_action", { clearBreadcrumbs: true });
    }

    // ---------------------------------------------------------------- scanning
    async onScan(barcode) {
        barcode = (barcode || "").trim();
        if (!barcode) {
            return;
        }
        const screen = this.state.screen;
        if (DOC_MODELS[screen]) {
            const res = await this.orm.call(DOC_MODELS[screen], "athera_barcode_scan", [
                [this.state.docId],
                barcode,
                this.state.ctx,
            ]);
            this.state.doc = res.data;
            await this.afterScan(res);
        } else if (screen === "count") {
            const res = await this.orm.call("stock.quant", "athera_barcode_count_scan", [barcode, this.state.ctx]);
            this.state.count = res.data;
            await this.afterScan(res);
        } else {
            const res = await this.orm.call("athera.barcode", "open_document", [barcode]);
            if (res.ok) {
                await this.open(res.screen, res);
            } else {
                this.showMessage(res.message, false);
            }
        }
    }

    async afterScan(res) {
        this.state.ctx = res.ctx || {};
        this.showMessage(res.message, res.ok);
        if (res.action) {
            await this.action.doAction(res.action, { onClose: () => this.reload() });
        }
        if (res.command) {
            await this.runCommand(res.command);
        }
    }

    showMessage(text, ok) {
        this.state.message = text ? { text, ok } : null;
        if (!ok) {
            this.errorSound.currentTime = 0;
            this.errorSound.play().catch(() => {});
        } else if ("vibrate" in window.navigator) {
            window.navigator.vibrate(50);
        }
    }

    async runCommand(command) {
        const screen = this.state.screen;
        if (command === "MAIN") {
            return this.goMain();
        }
        if (command === "PRINT" && DOC_MODELS[screen]) {
            const method = screen === "batch" ? "action_print" : "do_print_picking";
            const action = await this.orm.call(DOC_MODELS[screen], method, [[this.state.docId]]);
            return this.action.doAction(action);
        }
        if (command === "SCRAP" && screen === "picking") {
            return this.action.doAction(
                {
                    type: "ir.actions.act_window",
                    res_model: "stock.scrap",
                    views: [[false, "form"]],
                    target: "new",
                    context: { default_picking_id: this.state.docId },
                },
                { onClose: () => this.reload() }
            );
        }
        if (command === "CANCEL" && DOC_MODELS[screen]) {
            this.dialog.add(ConfirmationDialog, {
                body: _t("Cancel %s?", this.state.doc.name),
                confirmLabel: _t("Cancel it"),
                cancelLabel: _t("Keep"),
                confirm: async () => {
                    await this.orm.call(DOC_MODELS[screen], "action_cancel", [[this.state.docId]]);
                    await this.reload();
                },
                cancel: () => {},
            });
        }
    }

    async onManualSubmit(ev) {
        ev.preventDefault();
        const code = this.manual();
        this.manual.set("");
        await this.onScan(code);
    }

    async openCamera() {
        try {
            const code = await scanBarcode(this.env, "environment");
            if (code) {
                await this.onScan(code);
            }
        } catch (error) {
            this.notification.add(error.message || _t("Please, scan again."), { type: "warning" });
        }
    }

    // ---------------------------------------------------------------- lines
    lineClass(row) {
        if (!row.scanned) {
            return "o_athera_bc_open";
        }
        if (row.demand && row.scanned < row.demand) {
            return "o_athera_bc_partial";
        }
        if (row.demand && row.scanned > row.demand) {
            return "o_athera_bc_over";
        }
        return "o_athera_bc_done";
    }

    async callDoc(method, args) {
        const screen = this.state.screen;
        try {
            this.state.doc = await this.orm.call(DOC_MODELS[screen], method, [[this.state.docId], ...args]);
            this.state.message = null;
        } catch (error) {
            this.showMessage(error.data?.message || error.message, false);
        }
    }

    async addOne(row) {
        if (row.id) {
            await this.callDoc("athera_barcode_set_qty", [row.id, row.scanned + 1]);
        } else if (row.barcode) {
            await this.onScan(row.barcode);
        } else {
            const res = await this.orm.call(DOC_MODELS[this.state.screen], "athera_barcode_add_product", [
                [this.state.docId],
                row.product_id,
                this.state.ctx,
            ]);
            this.state.doc = res.data;
            this.state.ctx = res.ctx;
        }
    }

    async removeOne(row) {
        if (row.id && row.scanned > 0) {
            await this.callDoc("athera_barcode_set_qty", [row.id, row.scanned - 1]);
        }
    }

    async fill(row) {
        if (row.id) {
            await this.callDoc("athera_barcode_fill", [row.id]);
        }
    }

    startEdit(row) {
        this.state.editId = row.id;
        this.editQty.set(String(row.scanned ?? row.counted ?? 0));
    }

    async saveEdit() {
        const qty = parseFloat(String(this.editQty()).replace(",", "."));
        if (isNaN(qty)) {
            return this.showMessage(_t("Type a number."), false);
        }
        const id = this.state.editId;
        this.state.editId = null;
        if (this.state.screen === "count") {
            this.state.count = await this.orm.call("stock.quant", "athera_barcode_count_set", [id, qty, this.state.ctx]);
        } else {
            await this.callDoc("athera_barcode_set_qty", [id, qty]);
        }
    }

    addProduct() {
        this.dialog.add(SelectCreateDialog, {
            title: _t("Add product"),
            resModel: "product.product",
            domain: [["is_storable", "=", true]],
            multiSelect: false,
            noCreate: true,
            onSelected: async ([productId]) => {
                const model = this.state.screen === "count" ? null : DOC_MODELS[this.state.screen];
                if (!model) {
                    return;
                }
                const res = await this.orm.call(model, "athera_barcode_add_product", [
                    [this.state.docId],
                    productId,
                    this.state.ctx,
                ]);
                this.state.doc = res.data;
                this.state.ctx = res.ctx;
                this.showMessage(res.message, res.ok);
            },
        });
    }

    validate() {
        return this.onScan("ATH.VALIDATE");
    }

    putInPack() {
        return this.onScan("ATH.PACK");
    }

    // ---------------------------------------------------------------- count
    async countLocation() {
        if (!this.state.ctx.location_id) {
            return this.showMessage(_t("Scan a location first."), false);
        }
        this.state.count = await this.orm.call("stock.quant", "athera_barcode_count_location_all", [
            this.state.ctx.location_id,
        ]);
    }

    async applyCounts() {
        const ids = this.state.count.rows.filter((r) => r.counted !== null).map((r) => r.id);
        try {
            const action = await this.orm.call("stock.quant", "athera_barcode_count_apply", [ids]);
            if (action) {
                await this.action.doAction(action, { onClose: () => this.reload() });
            } else {
                this.showMessage(_t("Counts applied."), true);
                await this.reload();
            }
        } catch (error) {
            this.showMessage(error.data?.message || error.message, false);
        }
    }

    printCommands() {
        return this.action.doAction("athera_stock_barcode.action_print_command_sheet");
    }
}

registry.category("actions").add("athera_stock_barcode.main", AtheraBarcodeApp);
