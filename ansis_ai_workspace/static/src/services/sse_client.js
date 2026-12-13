/** @odoo-module **/

/**
 * Stream Server-Sent Events (SSE) over a POST fetch() call with AbortController support.
 */
export async function streamSSE(url, payload, { onEvent, signal } = {}) {
    const csrfToken = (window.odoo && window.odoo.csrf_token) || "";
    const response = await fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: {
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "X-CSRF-Token": csrfToken,
        },
        body: JSON.stringify({ ...payload, csrf_token: csrfToken }),
        signal,
    });

    if (!response.ok) {
        const text = await response.text().catch(() => "");
        throw new Error(text || `HTTP ${response.status}`);
    }
    if (!response.body) {
        throw new Error("Streaming response body is unavailable.");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    const dispatchBlock = (block) => {
        const lines = block.split(/\r?\n/);
        let eventName = "message";
        const dataLines = [];
        for (const line of lines) {
            if (!line || line.startsWith(":")) {
                continue;
            }
            if (line.startsWith("event:")) {
                eventName = line.slice(6).trim();
            } else if (line.startsWith("data:")) {
                dataLines.push(line.slice(5).trimStart());
            }
        }
        if (!dataLines.length) {
            return;
        }
        const raw = dataLines.join("\n");
        let parsed = raw;
        try {
            parsed = JSON.parse(raw);
        } catch {
            // Keep raw text if non-JSON
        }
        if (onEvent) {
            onEvent(eventName, parsed);
        }
    };

    while (true) {
        const { done, value } = await reader.read();
        if (done) {
            break;
        }
        buffer += decoder.decode(value, { stream: true });
        let sepIdx = buffer.indexOf("\n\n");
        while (sepIdx !== -1) {
            const block = buffer.slice(0, sepIdx);
            buffer = buffer.slice(sepIdx + 2);
            if (block.trim()) {
                dispatchBlock(block);
            }
            sepIdx = buffer.indexOf("\n\n");
        }
    }
    if (buffer.trim()) {
        dispatchBlock(buffer);
    }
}
