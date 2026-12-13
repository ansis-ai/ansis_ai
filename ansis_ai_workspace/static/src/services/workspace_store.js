/** @odoo-module **/

import { reactive } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { streamSSE } from "./sse_client";

export const workspaceStoreService = {
    dependencies: ["bus_service", "notification", "action"],
    start(env, { bus_service, notification, action }) {
        let abortController = null;

        const state = reactive({
            loaded: false,
            loading: false,
            error: "",
            user: null,
            bots: [],
            sessions: [],
            models: [],
            pendingApprovals: [],
            byok: {
                has_user_key: false,
                key_masked: "",
                last_test_status: "untested",
                has_company_fallback: false,
                ready: false,
                provider_type: "gemini",
                providers: {},
            },
            activeRailTab: "chats", // chats | bots | needs_you | settings
            includeArchived: false,
            searchQuery: "",
            activeSessionId: null,
            messages: [],
            streaming: false,
            streamBuffer: {
                text: "",
                thought: "",
                citations: [],
                toolSteps: [],
                cost_usd: 0,
                duration_ms: 0,
            },
            contextPanelOpen: true,
            drawerOpen: false,
            viewingRecord: null,
            viewingDismissed: false,
        });

        const refreshViewingRecord = async () => {
            if (state.viewingDismissed) {
                return;
            }
            try {
                const ctrl = action.currentController;
                const props = ctrl && ctrl.props;
                const st = ctrl && ctrl.state;
                const resModel = (props && props.resModel) || (ctrl && ctrl.action && ctrl.action.res_model) || "";
                const resId = Number((props && props.resId) || (st && st.resId) || 0);
                if (!resModel || !resId || resModel.startsWith("ai.")) {
                    state.viewingRecord = null;
                    return;
                }
                if (
                    state.viewingRecord &&
                    state.viewingRecord.res_model === resModel &&
                    state.viewingRecord.res_id === resId
                ) {
                    return;
                }
                const res = await rpc("/ansis_ai/workspace/record_context", {
                    res_model: resModel,
                    res_id: resId,
                });
                state.viewingRecord = (res && res.record) || null;
            } catch {
                // Ignore transient route transitions
            }
        };

        const bootstrap = async ({ selectFirst = true } = {}) => {
            state.loading = true;
            state.error = "";
            try {
                const data = await rpc("/ansis_ai/workspace/bootstrap", {
                    include_archived: state.includeArchived,
                    search_text: state.searchQuery,
                });
                state.user = data.user;
                state.bots = data.bots || [];
                state.sessions = data.sessions || [];
                state.pendingApprovals = data.pending_approvals || [];
                state.byok = data.byok || state.byok;
                state.models = data.models || [];
                state.loaded = true;

                if (selectFirst && !state.activeSessionId && state.sessions.length) {
                    await selectSession(state.sessions[0].id);
                } else if (state.activeSessionId) {
                    const stillThere = state.sessions.some((s) => s.id === state.activeSessionId);
                    if (!stillThere && state.sessions.length) {
                        await selectSession(state.sessions[0].id);
                    }
                }
            } catch (err) {
                state.error = err?.data?.message || err?.message || "Failed to load AI Workspace.";
            } finally {
                state.loading = false;
            }
        };

        const selectSession = async (sessionId) => {
            state.activeSessionId = sessionId;
            try {
                const res = await rpc("/ansis_ai/workspace/session/messages", {
                    session_id: sessionId,
                });
                state.messages = res.messages || [];
            } catch (err) {
                notification.add(err?.message || "Failed to load messages.", { type: "danger" });
            }
        };

        const createSession = async (agentId = null, title = null) => {
            const ctxRec =
                state.viewingRecord && !state.viewingDismissed
                    ? { res_model: state.viewingRecord.res_model, res_id: state.viewingRecord.res_id }
                    : null;
            const session = await rpc("/ansis_ai/workspace/session/create", {
                agent_id: agentId,
                title,
                context_record: ctxRec,
            });
            state.sessions = [session, ...state.sessions.filter((s) => s.id !== session.id)];
            state.activeSessionId = session.id;
            state.messages = [];
            state.activeRailTab = "chats";
            return session;
        };

        const updateSession = async (sessionId, vals) => {
            const updated = await rpc("/ansis_ai/workspace/session/update", {
                session_id: sessionId,
                ...vals,
            });
            state.sessions = state.sessions
                .map((s) => (s.id === updated.id ? updated : s))
                .filter((s) => state.includeArchived || !s.archived);
            return updated;
        };

        const activeSession = () => state.sessions.find((s) => s.id === state.activeSessionId) || null;

        const sendTurn = async ({ text = "", attachmentIds = [], resumeOnly = false } = {}) => {
            if (state.streaming) {
                return;
            }
            if (!state.activeSessionId) {
                await createSession();
            }
            const sessId = state.activeSessionId;
            state.error = "";
            state.streaming = true;
            state.streamBuffer = { text: "", thought: "", citations: [], toolSteps: [], cost_usd: 0, duration_ms: 0 };

            if (!resumeOnly && (text.trim() || attachmentIds.length)) {
                state.messages = [
                    ...state.messages,
                    {
                        id: `temp-user-${Date.now()}`,
                        role: "user",
                        content: text.trim(),
                        thinking: "",
                        citations: [],
                        tool_calls: [],
                        attachments: [],
                        metadata: state.viewingRecord ? { viewing: state.viewingRecord } : {},
                    },
                ];
            }

            abortController = new AbortController();
            const viewing = !state.viewingDismissed ? state.viewingRecord : null;
            let pausedForApproval = false;

            try {
                await streamSSE(
                    "/ansis_ai/workspace/stream",
                    {
                        session_id: sessId,
                        message: text,
                        attachment_ids: attachmentIds,
                        active_res_model: viewing ? viewing.res_model : "",
                        active_res_id: viewing ? viewing.res_id : 0,
                        resume_only: resumeOnly,
                    },
                    {
                        signal: abortController.signal,
                        onEvent: (evName, data) => {
                            if (evName === "token" && data.text) {
                                state.streamBuffer.text += data.text;
                            } else if (evName === "thought" && data.text) {
                                state.streamBuffer.thought += data.text;
                            } else if (evName === "citation" && data.url) {
                                state.streamBuffer.citations.push(data);
                            } else if (evName === "tool_start") {
                                state.streamBuffer.toolSteps.push({
                                    id: data.tool_call_id,
                                    name: data.name,
                                    arguments: data.arguments,
                                    status: "running",
                                    result: null,
                                });
                            } else if (evName === "tool_result") {
                                const step = state.streamBuffer.toolSteps.find(
                                    (t) => t.id === data.tool_call_id
                                );
                                if (step) {
                                    step.status = "done";
                                    step.result = data.result;
                                }
                            } else if (evName === "approval_required" && data.approval) {
                                pausedForApproval = true;
                                state.pendingApprovals = [
                                    data.approval,
                                    ...state.pendingApprovals.filter((a) => a.id !== data.approval.id),
                                ];
                            } else if (evName === "done") {
                                state.streamBuffer.cost_usd = data.cost_usd || 0;
                                state.streamBuffer.duration_ms = data.duration_ms || 0;
                            } else if (evName === "error") {
                                state.error = data.message || "Streaming error";
                                notification.add(state.error, { type: "danger" });
                            }
                        },
                    }
                );
            } catch (err) {
                if (err?.name !== "AbortError") {
                    state.error = err?.message || "Connection interrupted.";
                    notification.add(state.error, { type: "danger" });
                }
            } finally {
                state.streaming = false;
                abortController = null;
                state.streamBuffer = { text: "", thought: "", citations: [], toolSteps: [], cost_usd: 0, duration_ms: 0 };
                await bootstrap({ selectFirst: false });
                if (state.activeSessionId === sessId) {
                    await selectSession(sessId);
                }
                if (pausedForApproval) {
                    notification.add("Agent paused for your approval in Needs You.", { type: "warning" });
                }
            }
        };

        const interrupt = async () => {
            if (!state.streaming || !state.activeSessionId) {
                return;
            }
            try {
                await rpc("/ansis_ai/workspace/interrupt", { session_id: state.activeSessionId });
            } catch {
                // Best effort server flag
            }
            if (abortController) {
                abortController.abort();
            }
        };

        const resolveApproval = async (approvalId, decision, answer = null) => {
            const res = await rpc(`/ansis_ai/workspace/approval/${approvalId}`, {
                decision,
                answer,
            });
            state.pendingApprovals = res.pending_approvals || [];
            const approvedSessionId = res.approval && res.approval.session_id;
            if (approvedSessionId && state.activeSessionId === approvedSessionId) {
                await selectSession(approvedSessionId);
                // Auto-resume the paused turn so the agent completes its reply
                await sendTurn({ resumeOnly: true });
            } else {
                await bootstrap({ selectFirst: false });
            }
        };

        const manageByok = async (actionName, apiKey = "", label = null, providerType = "gemini") => {
            const status = await rpc("/ansis_ai/workspace/byok", {
                action: actionName,
                api_key: apiKey,
                label,
                provider_type: providerType,
            });
            state.byok = status;
            return status;
        };

        const loadBotPersona = async (agentId) => {
            if (!agentId) {
                return null;
            }
            return await rpc("/ansis_ai/workspace/bot/persona", {
                agent_id: agentId,
                save: false,
            });
        };

        const saveBotPersona = async (agentId, soulMd, agentsMd, referenceMd = null) => {
            if (!agentId) {
                return null;
            }
            return await rpc("/ansis_ai/workspace/bot/persona", {
                agent_id: agentId,
                save: true,
                soul_md: soulMd,
                agents_md: agentsMd,
                reference_md: referenceMd,
            });
        };

        const loadUserProfile = async () => {
            return await rpc("/ansis_ai/workspace/user/profile", { save: false });
        };

        const saveUserProfile = async (userMarkdown, preferredLanguage = null) => {
            return await rpc("/ansis_ai/workspace/user/profile", {
                save: true,
                user_markdown: userMarkdown,
                preferred_language: preferredLanguage,
            });
        };

        const uploadFile = async (file, sessionId = null) => {
            const targetSession = sessionId || state.activeSessionId || (await createSession()).id;
            const form = new FormData();
            form.append("session_id", String(targetSession));
            form.append("file", file);
            const csrfToken = (window.odoo && window.odoo.csrf_token) || "";
            form.append("csrf_token", csrfToken);
            const resp = await fetch("/ansis_ai/workspace/upload", {
                method: "POST",
                credentials: "same-origin",
                headers: { "X-CSRF-Token": csrfToken },
                body: form,
            });
            const data = await resp.json();
            if (!resp.ok) {
                throw new Error(data.error || "Upload failed");
            }
            return data;
        };

        const toggleDrawer = async (force = null) => {
            state.drawerOpen = force === null ? !state.drawerOpen : Boolean(force);
            if (state.drawerOpen) {
                state.viewingDismissed = false;
                await refreshViewingRecord();
                if (!state.loaded) {
                    await bootstrap();
                }
            }
        };

        const openFullWorkspace = async () => {
            state.drawerOpen = false;
            await action.doAction("ansis_ai_workspace.action_ansis_ai_workspace_app");
        };

        const openAgentInDiscuss = async (agentId = null) => {
            try {
                const targetAgentId = agentId || state.selectedBotId || null;
                const res = await rpc("/ansis_ai/discuss/open_dm", {
                    agent_id: targetAgentId,
                });
                if (res && res.active_id) {
                    state.drawerOpen = false;
                    await action.doAction({
                        type: "ir.actions.client",
                        tag: "mail.action_discuss",
                        context: {
                            active_id: res.active_id,
                        },
                        params: {
                            active_id: res.active_id,
                        },
                    });
                }
            } catch (err) {
                notification.add(
                    err?.data?.message ||
                        "Install ANSIS AI Discuss Bridge or open Workspace to chat.",
                    { type: "warning" }
                );
            }
        };

        const openOdooRecord = async (resModel, resId) => {
            if (!resModel || !resId) {
                return;
            }
            await action.doAction({
                type: "ir.actions.act_window",
                res_model: resModel,
                res_id: Number(resId),
                views: [[false, "form"]],
                target: "current",
            });
        };

        // Subscribe to real-time Needs You notifications
        bus_service.subscribe("ansis_ai_workspace/event", async () => {
            if (!state.loaded) {
                return;
            }
            await bootstrap({ selectFirst: false });
            if (state.activeSessionId) {
                await selectSession(state.activeSessionId);
            }
        });

        // Global Alt+Shift+A Quick-Ask shortcut
        window.addEventListener("keydown", (ev) => {
            if (ev.altKey && ev.shiftKey && ev.code === "KeyA") {
                ev.preventDefault();
                toggleDrawer();
            }
        });

        return {
            state,
            user,
            bootstrap,
            selectSession,
            createSession,
            updateSession,
            activeSession,
            sendTurn,
            interrupt,
            resolveApproval,
            manageByok,
            loadBotPersona,
            saveBotPersona,
            loadUserProfile,
            saveUserProfile,
            uploadFile,
            toggleDrawer,
            refreshViewingRecord,
            openFullWorkspace,
            openAgentInDiscuss,
            openOdooRecord,
        };
    },
};

registry.category("services").add("ansis_ai_workspace.store", workspaceStoreService);
