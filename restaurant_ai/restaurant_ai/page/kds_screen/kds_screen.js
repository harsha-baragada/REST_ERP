frappe.pages['kds-screen'].on_page_load = function(wrapper) {
    const page = frappe.ui.make_app_page({
        parent: wrapper,
        title: 'Kitchen Display System',
        single_column: true
    });

    const station = frappe.utils.get_url_arg('station') || 'Main Kitchen';
    page.set_title(`KDS: ${station}`);

    // Create a container with responsive CSS grid layout
    const content_div = $(wrapper).find('.page-content');
    content_div.html(`
        <style>
            .kds-grid {
                display: grid;
                grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
                gap: 20px;
                padding: 20px;
            }
            .kds-card {
                background: var(--card-bg, #ffffff);
                border: 1px solid var(--border-color, #e2e8f0);
                border-radius: 12px;
                box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05), 0 2px 4px -1px rgba(0, 0, 0, 0.03);
                display: flex;
                flex-direction: column;
                overflow: hidden;
                transition: transform 0.2s ease, box-shadow 0.2s ease;
            }
            .kds-card:hover {
                transform: translateY(-2px);
                box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -2px rgba(0, 0, 0, 0.05);
            }
            .kds-header {
                padding: 16px;
                font-weight: bold;
                font-size: 16px;
                border-bottom: 1px solid var(--border-color, #e2e8f0);
                display: flex;
                justify-content: space-between;
                align-items: center;
            }
            .kds-body {
                padding: 16px;
                flex-grow: 1;
                font-size: 14px;
            }
            .kds-footer {
                padding: 12px 16px;
                background: var(--bg-light-gray, #f8fafc);
                border-top: 1px solid var(--border-color, #e2e8f0);
                display: flex;
                justify-content: flex-end;
            }
            .kds-time {
                font-size: 11px;
                color: var(--text-muted, #64748b);
                margin-top: 8px;
            }
            .badge-urgent { background: #ef4444; color: white; }
            .badge-high { background: #f97316; color: white; }
            .badge-normal { background: #3b82f6; color: white; }
        </style>
        <div class="kds-grid" id="kds-container"></div>
    `);

    const container = content_div.find('#kds-container');

    function loadTickets() {
        frappe.call({
            method: 'frappe.client.get_list',
            args: {
                doctype: 'Kitchen Ticket',
                filters: { station: station, status: ['in', ['Queued', 'Preparing']] },
                fields: ['name', 'table', 'status', 'priority', 'queued_at', 'items_html'],
                order_by: 'priority desc, queued_at asc',
                limit: 20
            },
            callback: function(r) {
                renderTickets(r.message || []);
            }
        });
    }

    function renderTickets(tickets) {
        container.empty();
        if (tickets.length === 0) {
            container.html(`<div style="grid-column: 1/-1; text-align: center; padding: 40px; color: var(--text-muted, #64748b);"><h3>No active tickets for ${station}</h3></div>`);
            return;
        }

        const colors = { 
            Queued: 'rgba(59, 130, 246, 0.05)', 
            Preparing: 'rgba(234, 179, 8, 0.05)'
        };

        tickets.forEach(t => {
            const priorityBadgeClass = t.priority === 'Urgent' ? 'badge-urgent' : (t.priority === 'High' ? 'badge-high' : 'badge-normal');
            const actionBtn = t.status === 'Queued' 
                ? `<button class="btn btn-warning btn-xs" onclick="updateStatus('${t.name}', 'Preparing')">Start Preparing</button>` 
                : `<button class="btn btn-success btn-xs" onclick="updateStatus('${t.name}', 'Ready')">Mark Ready</button>`;

            const card = `
                <div class="kds-card" style="background-color: ${colors[t.status] || '#fff'}">
                    <div class="kds-header">
                        <span>Table: ${t.table || 'N/A'}</span>
                        <span class="badge ${priorityBadgeClass}" style="padding: 3px 8px; border-radius: 9999px; font-size: 11px;">${t.priority}</span>
                    </div>
                    <div class="kds-body">
                        <div style="font-weight: 500; margin-bottom: 8px;">Ticket ID: ${t.name}</div>
                        <div class="items-container">${t.items_html || ''}</div>
                        <div class="kds-time">Queued: ${frappe.datetime.global_date_format(t.queued_at) + ' ' + frappe.datetime.get_time(t.queued_at)}</div>
                    </div>
                    <div class="kds-footer">
                        ${actionBtn}
                    </div>
                </div>
            `;
            container.append(card);
        });
    }

    window.updateStatus = function(ticket, status) {
        frappe.call({
            method: 'restaurant_ai.restaurant_ai.doctype.kitchen_ticket.kitchen_ticket.update_ticket_status',
            args: { ticket_name: ticket, status: status },
            callback: loadTickets
        });
    };

    // Real-time updates via WebSocket
    frappe.realtime.on('kitchen_ticket_update', loadTickets);

    loadTickets();
    
    // Cleanup event listener on page destroy
    wrapper.addEventListener('destroy', () => {
        frappe.realtime.off('kitchen_ticket_update', loadTickets);
    });

    // Fallback polling
    const interval = setInterval(loadTickets, 30000);
    wrapper.addEventListener('destroy', () => clearInterval(interval));
};
