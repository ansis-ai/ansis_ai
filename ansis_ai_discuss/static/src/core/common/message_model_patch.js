/** @odoo-module **/

import { Message } from "@mail/core/common/message_model";
import { Record } from "@mail/core/common/record";
import { patch } from "@web/core/utils/patch";

patch(Message.prototype, {
    setup() {
        super.setup(...arguments);
        this.ai_approval = Record.attr(null);
    },

    computeIsEmpty() {
        return super.computeIsEmpty() && !this.ai_approval;
    },
});
