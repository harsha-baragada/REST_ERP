frappe.pages['occupancy-dashboard'].on_page_load = function(wrapper) {
    const page = frappe.ui.make_app_page({
        parent: wrapper,
        title: 'Live Occupancy Dashboard',
        single_column: true
    });

    const html = `
    <div style="padding:16px">
      <div id="kpi-strip" style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:24px"></div>
      <div style="display:flex;gap:12px;margin-bottom:16px;flex-wrap:wrap">
        <select id="branch-filter" style="padding:6px 12px;border-radius:6px;border:1px solid #dee2e6">
          <option value="">All Branches</option>
        </select>
        <select id="section-filter" style="padding:6px 12px;border-radius:6px;border:1px solid #dee2e6">
          <option value="">All Sections</option>
          <option value="Normal">Normal</option>
          <option value="Premium">Premium</option>
          <option value="Private">Private</option>
          <option value="Couple">Couple</option>
        </select>
        <button id="refresh-btn" class="btn btn-sm btn-default">⟳ Refresh</button>
      </div>
      <div id="table-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:12px"></div>
    </div>`;
    $(wrapper).find('.page-content').html(html);

    const statusColors = {
        Available: { bg: '#d4edda', border: '#28a745', icon: '✅' },
        Occupied: { bg: '#f8d7da', border: '#dc3545', icon: '👥' },
        Reserved: { bg: '#fff3cd', border: '#ffc107', icon: '📅' },
        Cleaning: { bg: '#d1ecf1', border: '#17a2b8', icon: '🧹' }
    };

    function loadBranches() {
        frappe.call({
            method: 'frappe.client.get_list',
            args: { doctype: 'Company', fields: ['name'], limit: 50 },
            callback: r => {
                const sel = document.getElementById('branch-filter');
                (r.message || []).forEach(b => {
                    const o = document.createElement('option');
                    o.value = o.textContent = b.name;
                    sel.appendChild(o);
                });
            }
        });
    }

    function loadDashboard() {
        const branch = document.getElementById('branch-filter').value;
        const section = document.getElementById('section-filter').value;
        const filters = {};
        if (branch) filters.branch = branch;
        if (section) filters.section = section;

        frappe.call({
            method: 'frappe.client.get_list',
            args: {
                doctype: 'Table Master',
                filters,
                fields: ['name', 'table_number', 'status', 'section', 'capacity', 'last_status_change'],
                limit: 200,
                order_by: 'table_number'
            },
            callback: r => renderTables(r.message || [])
        });

        frappe.call({
            method: 'restaurant_ai.restaurant_ai.api.analytics.get_occupancy_dashboard',
            args: { branch },
            callback: r => renderKPIs(r.message || {})
        });
    }

    function renderKPIs(data) {
        const kpis = [
            { label: 'Occupancy Rate', value: (data.occupancy_rate || 0) + '%', color: '#FF6B35' },
            { label: 'Table Turnover', value: data.table_turnover || 0, color: '#28a745' },
            { label: 'Avg Dining Time', value: (data.avg_dining_duration_minutes || 0) + ' min', color: '#17a2b8' },
            { label: "Today's Revenue", value: '₹' + (data.total_revenue_today || 0).toLocaleString(), color: '#6f42c1' },
            { label: 'Sessions Today', value: data.total_sessions_today || 0, color: '#fd7e14' }
        ];
        document.getElementById('kpi-strip').innerHTML = kpis.map(k => `
            <div style="background:white;border-radius:10px;padding:16px 20px;min-width:140px;box-shadow:0 2px 8px rgba(0,0,0,0.06);border-left:4px solid ${k.color}">
                <div style="font-size:22px;font-weight:700;color:${k.color}">${k.value}</div>
                <div style="font-size:12px;color:#6c757d;margin-top:4px">${k.label}</div>
            </div>`).join('');
    }

    function renderTables(tables) {
        const grid = document.getElementById('table-grid');
        if (!tables.length) { grid.innerHTML = '<p style="color:#6c757d;grid-column:1/-1">No tables found.</p>'; return; }
        grid.innerHTML = tables.map(t => {
            const s = statusColors[t.status] || { bg: '#f8f9fa', border: '#dee2e6', icon: '❓' };
            const since = t.last_status_change ?
                frappe.datetime.prettyDate(t.last_status_change) : '';
            return `
            <div style="background:${s.bg};border:2px solid ${s.border};border-radius:10px;padding:14px;cursor:pointer"
                 onclick="showTableActions('${t.name}','${t.table_number}','${t.status}')">
                <div style="font-size:24px;text-align:center">${s.icon}</div>
                <div style="font-weight:700;text-align:center;font-size:16px;margin-top:6px">T-${t.table_number}</div>
                <div style="font-size:12px;text-align:center;color:#495057">${t.section}</div>
                <div style="font-size:11px;text-align:center;color:#6c757d">Cap: ${t.capacity}</div>
                <div style="font-size:10px;text-align:center;color:#adb5bd;margin-top:4px">${since}</div>
                <div style="text-align:center;margin-top:8px">
                    <span style="font-size:11px;background:${s.border};color:white;padding:2px 8px;border-radius:10px">${t.status}</span>
                </div>
            </div>`;
        }).join('');
    }

    window.showTableActions = function(name, num, currentStatus) {
        const nextStatus = { Available: 'Occupied', Occupied: 'Cleaning', Cleaning: 'Available', Reserved: 'Occupied' };
        frappe.confirm(
            `Table T-${num} is currently <b>${currentStatus}</b>.<br>Change to <b>${nextStatus[currentStatus]}</b>?`,
            () => {
                frappe.call({
                    method: 'frappe.client.set_value',
                    args: { doctype: 'Table Master', name, fieldname: 'status', value: nextStatus[currentStatus] },
                    callback: loadDashboard
                });
            }
        );
    };

    // Real-time updates
    frappe.realtime.on('table_status_update', loadDashboard);

    document.getElementById('refresh-btn').onclick = loadDashboard;
    document.getElementById('branch-filter').onchange = loadDashboard;
    document.getElementById('section-filter').onchange = loadDashboard;

    loadBranches();
    loadDashboard();
    setInterval(loadDashboard, 60000);
};
