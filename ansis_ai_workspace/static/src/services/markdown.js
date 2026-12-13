/** @odoo-module **/

import { markup } from "@odoo/owl";

function escapeHtml(str) {
    return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function sanitizeUrl(url) {
    const raw = String(url || "").trim();
    if (/^(https?:\/\/|\/)/i.test(raw)) {
        return escapeHtml(raw);
    }
    return "#";
}

function formatInline(escapedLine) {
    // Inline code
    let out = escapedLine.replace(/`([^`]+)`/g, '<code class="o-ai-inline-code">$1</code>');
    // Markdown links [label](url)
    out = out.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, label, href) => {
        const safeHref = sanitizeUrl(href);
        return `<a href="${safeHref}" target="_blank" rel="noopener noreferrer">${label}</a>`;
    });
    // Bold & italic
    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    out = out.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    return out;
}

/**
 * Render Markdown safely into OWL markup() with full HTML escaping and safe URL filtering.
 */
export function renderMarkdown(text) {
    if (!text) {
        return markup("");
    }
    const raw = String(text).replace(/\r\n/g, "\n");
    const segments = raw.split(/```/);
    const htmlParts = [];

    for (let i = 0; i < segments.length; i++) {
        if (i % 2 === 1) {
            const firstNl = segments[i].indexOf("\n");
            const lang = firstNl !== -1 ? escapeHtml(segments[i].slice(0, firstNl).trim()) : "";
            const code = firstNl !== -1 ? segments[i].slice(firstNl + 1) : segments[i];
            htmlParts.push(
                `<pre class="o-ai-code-block">${lang ? `<span class="o-ai-code-lang">${lang}</span>` : ""}<code>${escapeHtml(code)}</code></pre>`
            );
            continue;
        }

        const lines = segments[i].split("\n");
        let inList = false;
        let listTag = "ul";
        let tableRows = [];

        const flushList = () => {
            if (inList) {
                htmlParts.push(`</${listTag}>`);
                inList = false;
            }
        };

        const flushTable = () => {
            if (!tableRows.length) {
                return;
            }
            const rows = tableRows.filter((r) => !/^\s*\|?[\s:-]+\|/.test(r));
            if (rows.length) {
                let tableHtml = '<div class="o-ai-table-wrap"><table class="o-ai-md-table">';
                rows.forEach((row, idx) => {
                    const cells = row
                        .trim()
                        .replace(/^\|/, "")
                        .replace(/\|$/, "")
                        .split("|")
                        .map((c) => formatInline(escapeHtml(c.trim())));
                    const tag = idx === 0 ? "th" : "td";
                    tableHtml += `<tr>${cells.map((c) => `<${tag}>${c}</${tag}>`).join("")}</tr>`;
                });
                tableHtml += "</table></div>";
                htmlParts.push(tableHtml);
            }
            tableRows = [];
        };

        for (const line of lines) {
            const trimmed = line.trim();
            if (trimmed.startsWith("|") && trimmed.includes("|")) {
                flushList();
                tableRows.push(line);
                continue;
            }
            flushTable();

            if (!trimmed) {
                flushList();
                continue;
            }

            const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
            if (headingMatch) {
                flushList();
                const lvl = Math.min(headingMatch[1].length + 1, 5);
                htmlParts.push(`<h${lvl} class="o-ai-md-h">${formatInline(escapeHtml(headingMatch[2]))}</h${lvl}>`);
                continue;
            }

            const ulMatch = trimmed.match(/^[-*]\s+(.+)$/);
            if (ulMatch) {
                if (!inList || listTag !== "ul") {
                    flushList();
                    listTag = "ul";
                    inList = true;
                    htmlParts.push('<ul class="o-ai-md-list">');
                }
                htmlParts.push(`<li>${formatInline(escapeHtml(ulMatch[1]))}</li>`);
                continue;
            }

            const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
            if (olMatch) {
                if (!inList || listTag !== "ol") {
                    flushList();
                    listTag = "ol";
                    inList = true;
                    htmlParts.push('<ol class="o-ai-md-list">');
                }
                htmlParts.push(`<li>${formatInline(escapeHtml(olMatch[1]))}</li>`);
                continue;
            }

            flushList();
            if (trimmed.startsWith("> ")) {
                htmlParts.push(`<blockquote class="o-ai-md-quote">${formatInline(escapeHtml(trimmed.slice(2)))}</blockquote>`);
            } else {
                htmlParts.push(`<p>${formatInline(escapeHtml(trimmed))}</p>`);
            }
        }

        flushList();
        flushTable();
    }

    return markup(htmlParts.join(""));
}
