/** @odoo-module **/

import { Component, onMounted, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class SystrayWorkspaceButton extends Component {
    static template = "ansis_ai_workspace.SystrayButton";
    static props = {};

    setup() {
        this.store = useService("ansis_ai_workspace.store");
        this.state = useState(this.store.state);

        onMounted(async () => {
            if (!this.state.loaded) {
                await this.store.bootstrap({ selectFirst: false }).catch(() => {});
            }
        });
    }

    async onClick() {
        await this.store.toggleDrawer();
    }
}

registry.category("systray").add(
    "ansis_ai_workspace.SystrayButton",
    { Component: SystrayWorkspaceButton },
    { sequence: 25 }
);
