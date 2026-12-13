/** @odoo-module **/

import { Component, onMounted, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

const PROVIDER_META = [
    { id: "gemini", label: "Google Gemini", placeholder: "AIza...", hint: "Google AI Studio personal API key" },
    { id: "ollama", label: "Ollama Cloud", placeholder: "ollama_...", hint: "Ollama Cloud key (https://ollama.com/v1) — local Ollama works without a key" },
    { id: "openai", label: "OpenAI", placeholder: "sk-...", hint: "OpenAI / OpenRouter compatible API key" },
    { id: "anthropic", label: "Anthropic Claude", placeholder: "sk-ant-...", hint: "Anthropic Claude API key" },
];

export class ByokSettings extends Component {
    static template = "ansis_ai_workspace.ByokSettings";
    static props = {};

    setup() {
        this.store = useService("ansis_ai_workspace.store");
        this.notification = useService("notification");
        this.state = useState(this.store.state);
        this.providers = PROVIDER_META;
        this.local = useState({
            providerType: "gemini",
            apiKey: "",
            busy: false,
            userMarkdown: "",
            preferredLanguage: "English",
            profileLoaded: false,
            profileBusy: false,
        });
        onMounted(() => this.loadProfile());
    }

    async loadProfile() {
        try {
            const prof = await this.store.loadUserProfile();
            if (prof) {
                this.local.userMarkdown = prof.user_markdown || "";
                this.local.preferredLanguage = prof.preferred_language || "English";
                this.local.profileLoaded = true;
            }
        } catch (err) {
            this.notification.add(err?.data?.message || err?.message || "Failed to load USER.md profile.", { type: "warning" });
        }
    }

    async onSaveProfile() {
        this.local.profileBusy = true;
        try {
            await this.store.saveUserProfile(this.local.userMarkdown, this.local.preferredLanguage);
            this.notification.add("Your USER.md context has been saved.", { type: "success" });
        } catch (err) {
            this.notification.add(err?.data?.message || err?.message || "Failed to save USER.md.", { type: "danger" });
        } finally {
            this.local.profileBusy = false;
        }
    }

    get selectedMeta() {
        return PROVIDER_META.find((p) => p.id === this.local.providerType) || PROVIDER_META[0];
    }

    get activeByok() {
        const providersMap = (this.state.byok && this.state.byok.providers) || {};
        return providersMap[this.local.providerType] || this.state.byok || {};
    }

    selectProvider(ptype) {
        this.local.providerType = ptype;
        this.local.apiKey = "";
    }

    async onSave() {
        this.local.busy = true;
        try {
            await this.store.manageByok("save", this.local.apiKey, null, this.local.providerType);
            this.local.apiKey = "";
            this.notification.add(`${this.selectedMeta.label} API key encrypted and saved.`, { type: "success" });
        } catch (err) {
            this.notification.add(err?.data?.message || err?.message || "Failed to save key.", { type: "danger" });
        } finally {
            this.local.busy = false;
        }
    }

    async onTest() {
        this.local.busy = true;
        try {
            await this.store.manageByok("test", "", null, this.local.providerType);
            this.notification.add(`${this.selectedMeta.label} API key verified successfully.`, { type: "success" });
        } catch (err) {
            this.notification.add(err?.data?.message || err?.message || "Verification failed.", { type: "danger" });
        } finally {
            this.local.busy = false;
        }
    }

    async onClear() {
        this.local.busy = true;
        try {
            await this.store.manageByok("clear", "", null, this.local.providerType);
            this.notification.add(`Personal ${this.selectedMeta.label} API key removed.`, { type: "info" });
        } catch (err) {
            this.notification.add(err?.data?.message || err?.message || "Failed to remove key.", { type: "danger" });
        } finally {
            this.local.busy = false;
        }
    }
}
