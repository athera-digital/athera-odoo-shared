import { FormRenderer } from "@web/views/form/form_renderer";
import { patch } from "@web/core/utils/patch";

// mail decides the chatter position in FormRenderer.mailLayout(): on XXL screens it returns a
// "side" layout. Map those to their "bottom" counterparts; COMBO (attachment preview on the side,
// chatter below) and the smaller-screen layouts are already bottom layouts and stay as they are.
const BOTTOM_LAYOUT = {
    SIDE_CHATTER: "BOTTOM_CHATTER",
    EXTERNAL_COMBO_XXL: "EXTERNAL_COMBO",
};

patch(FormRenderer.prototype, {
    mailLayout() {
        const layout = super.mailLayout(...arguments);
        return BOTTOM_LAYOUT[layout] || layout;
    },
});
