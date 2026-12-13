/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ByokSettings } from "./byok_settings";

export class SettingsApp extends Component {
    static template = "ansis_ai_workspace.SettingsApp";
    static components = { ByokSettings };
    static props = ["*"];

    setup() {
        this.store = useService("ansis_ai_workspace.store");
        this.state = useState(this.store.state);

        onWillStart(async () => {
            if (!this.state.loaded) {
                await this.store.bootstrap({ selectFirst: false });
            }
        });
    }
}

registry.category("actions").add("ansis_ai_workspace.settings", SettingsApp);
