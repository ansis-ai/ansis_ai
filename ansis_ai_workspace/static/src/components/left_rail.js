/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class LeftRail extends Component {
    static template = "ansis_ai_workspace.LeftRail";
    static props = {};

    setup() {
        this.store = useService("ansis_ai_workspace.store");
        this.state = useState(this.store.state);
    }

    get pendingCount() {
        return (this.state.pendingApprovals || []).length;
    }

    selectTab(tab) {
        this.state.activeRailTab = tab;
    }
}
