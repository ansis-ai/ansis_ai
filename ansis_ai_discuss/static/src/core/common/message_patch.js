/** @odoo-module **/

import { Message } from "@mail/core/common/message";
import { patch } from "@web/core/utils/patch";
import { DiscussApprovalCard } from "./discuss_approval_card";

patch(Message, {
    components: {
        ...Message.components,
        DiscussApprovalCard,
    },
});
