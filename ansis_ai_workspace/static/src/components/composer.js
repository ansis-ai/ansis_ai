/** @odoo-module **/

import { Component, useRef, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

const SLASH_COMMANDS = [
    { cmd: "/new", desc: "Start a fresh chat session" },
    { cmd: "/search", desc: "Toggle Google Search grounding" },
    { cmd: "/model", desc: "Switch to Gemini 4 Neon / Carbon / Hydrogen" },
    { cmd: "/help", desc: "Show available workspace shortcuts" },
];

export class Composer extends Component {
    static template = "ansis_ai_workspace.Composer";
    static props = {
        compact: { type: Boolean, optional: true },
    };

    setup() {
        this.store = useService("ansis_ai_workspace.store");
        this.notification = useService("notification");
        this.state = useState(this.store.state);
        this.textareaRef = useRef("textarea");
        this.fileInputRef = useRef("fileInput");
        this.local = useState({
            text: "",
            stagedFiles: [],
            uploading: false,
        });
    }

    get canSend() {
        return Boolean(
            !this.state.streaming &&
            !this.local.uploading &&
            (this.local.text.trim() || this.local.stagedFiles.length)
        );
    }

    get filteredSlashCommands() {
        const val = this.local.text.trim();
        if (!val.startsWith("/") || val.includes(" ")) {
            return [];
        }
        return SLASH_COMMANDS.filter((c) => c.cmd.startsWith(val.toLowerCase()));
    }

    async applySlashCommand(cmdObj) {
        if (cmdObj.cmd === "/new") {
            this.local.text = "";
            await this.store.createSession();
        } else if (cmdObj.cmd === "/search") {
            this.local.text = "";
            const sess = this.store.activeSession();
            if (sess) {
                await this.store.updateSession(sess.id, { enable_web_search: !sess.enable_web_search });
                this.notification.add(
                    `Google Search grounding ${!sess.enable_web_search ? "enabled" : "disabled"}.`,
                    { type: "info" }
                );
            }
        } else if (cmdObj.cmd === "/model") {
            this.local.text = "";
            const sess = this.store.activeSession();
            if (sess) {
                const next = sess.model_override === "gemini-4-neon" ? "gemini-4-hydrogen" : "gemini-4-neon";
                await this.store.updateSession(sess.id, { model_override: next });
                this.notification.add(`Switched model to ${next}.`, { type: "info" });
            }
        } else if (cmdObj.cmd === "/help") {
            this.local.text = "";
            this.notification.add("Shortcuts: Alt+Shift+A toggles Quick-Ask; drop or paste files to attach.", {
                type: "info",
            });
        }
    }

    dismissViewing() {
        this.state.viewingDismissed = true;
    }

    async reattachViewing() {
        this.state.viewingDismissed = false;
        await this.store.refreshViewingRecord();
    }

    triggerFilePicker() {
        if (this.fileInputRef.el) {
            this.fileInputRef.el.click();
        }
    }

    async uploadFiles(fileList) {
        if (!fileList || !fileList.length) {
            return;
        }
        this.local.uploading = true;
        try {
            for (const file of fileList) {
                const uploaded = await this.store.uploadFile(file);
                this.local.stagedFiles.push(uploaded);
            }
        } catch (err) {
            this.notification.add(err?.message || "File upload failed.", { type: "danger" });
        } finally {
            this.local.uploading = false;
            if (this.fileInputRef.el) {
                this.fileInputRef.el.value = "";
            }
        }
    }

    async onFilePicked(ev) {
        await this.uploadFiles(ev.target.files);
    }

    onDragOver() {}

    async onDrop(ev) {
        const files = ev.dataTransfer && ev.dataTransfer.files;
        if (files && files.length) {
            await this.uploadFiles(files);
        }
    }

    async onPaste(ev) {
        const items = ev.clipboardData && ev.clipboardData.items;
        if (!items) {
            return;
        }
        const files = [];
        for (const item of items) {
            if (item.kind === "file") {
                const f = item.getAsFile();
                if (f) {
                    files.push(f);
                }
            }
        }
        if (files.length) {
            await this.uploadFiles(files);
        }
    }

    removeAttachment(attId) {
        this.local.stagedFiles = this.local.stagedFiles.filter((f) => f.id !== attId);
    }

    async onKeyDown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            await this.onSend();
        }
    }

    async onSend() {
        if (!this.canSend) {
            return;
        }
        const trimmed = this.local.text.trim();
        const matchCmd = SLASH_COMMANDS.find((c) => c.cmd === trimmed.toLowerCase());
        if (matchCmd && !this.local.stagedFiles.length) {
            await this.applySlashCommand(matchCmd);
            return;
        }
        const text = this.local.text;
        const attIds = this.local.stagedFiles.map((f) => f.id);
        this.local.text = "";
        this.local.stagedFiles = [];
        await this.store.sendTurn({ text, attachmentIds: attIds });
    }

    async onStop() {
        await this.store.interrupt();
    }
}
