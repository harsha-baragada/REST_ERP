frappe.pages['qr-menu'].on_page_load = function(wrapper) {
    const page = frappe.ui.make_app_page({
        parent: wrapper,
        title: 'QR Customer Menu',
        single_column: true
    });
    
    $(wrapper).find('.page-content').html(`
        <div style="padding: 20px; text-align: center; color: var(--text-muted, #64748b);">
            <h2>QR Ordering Menu</h2>
            <p>Self-ordering customer interface linked directly to table identifiers (Phase 2).</p>
        </div>
    `);
};
