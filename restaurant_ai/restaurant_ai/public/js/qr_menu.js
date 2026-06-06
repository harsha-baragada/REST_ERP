const params = new URLSearchParams(window.location.search);
const TABLE = params.get('table');
let cart = [];
let lang = 'en';
let allItems = [];

const labels = {
  en: { addToCart: 'Add', placeOrder: 'Place Order', cart: 'Your Order', empty: 'No items available' },
  hi: { addToCart: 'जोड़ें', placeOrder: 'ऑर्डर करें', cart: 'आपका ऑर्डर', empty: 'कोई आइटम नहीं' },
  te: { addToCart: 'జోడించు', placeOrder: 'ఆర్డర్ చేయి', cart: 'మీ ఆర్డర్', empty: 'అంశాలు లేవు' }
};

async function init() {
  document.getElementById('restaurant-name').textContent =
    (typeof frappe !== 'undefined' && frappe.boot && frappe.boot.sysdefaults && frappe.boot.sysdefaults.company) || 'Restaurant';
  document.getElementById('table-badge').textContent = 'Table ' + (TABLE || '');
  await loadMenu();
}

async function loadMenu() {
  const res = await fetch(`/api/method/restaurant_ai.restaurant_ai.api.ordering.get_menu_items`);
  const data = await res.json();
  allItems = data.message || [];
  renderCategories();
  renderItems(allItems);
}

function setLang(l) {
  lang = l;
  document.querySelectorAll('.lang-btn').forEach(b => b.classList.remove('active'));
  event.target.classList.add('active');
  renderItems(allItems);
}

function renderCategories() {
  const cats = [...new Set(allItems.map(i => i.item_group))];
  const el = document.getElementById('category-tabs');
  el.innerHTML = '<button onclick="renderItems(allItems)" class="cat-btn active">All</button>' +
    cats.map(c => `<button class="cat-btn" onclick="filterCat('${c}')">${c}</button>`).join('');
}

function filterCat(cat) {
  document.querySelectorAll('.cat-btn').forEach(b => b.classList.remove('active'));
  event.target.classList.add('active');
  renderItems(allItems.filter(i => i.item_group === cat));
}

function renderItems(items) {
  const grid = document.getElementById('menu-grid');
  if (!items.length) { grid.innerHTML = `<p class="empty">${labels[lang].empty}</p>`; return; }
  grid.innerHTML = items.map(item => `
    <div class="menu-card">
      ${item.image ? `<img src="${item.image}" alt="${item.item_name}" loading="lazy">` : '<div class="no-img">🍽️</div>'}
      <div class="card-body">
        <h4>${item.item_name}</h4>
        ${item.description ? `<p class="desc">${item.description}</p>` : ''}
        <div class="card-footer">
          <span class="price">₹${item.standard_rate || 0}</span>
          <button onclick="addToCart('${item.name}','${item.item_name}',${item.standard_rate || 0})"
            class="add-btn">${labels[lang].addToCart}</button>
        </div>
      </div>
    </div>
  `).join('');
}

function addToCart(code, name, rate) {
  const existing = cart.find(i => i.item_code === code);
  if (existing) { existing.qty++; }
  else { cart.push({ item_code: code, item_name: name, rate, qty: 1 }); }
  updateCartBar();
}

function updateCartBar() {
  const bar = document.getElementById('cart-bar');
  const count = cart.reduce((s, i) => s + i.qty, 0);
  const total = cart.reduce((s, i) => s + i.qty * i.rate, 0);
  if (count === 0) { bar.style.display = 'none'; return; }
  bar.style.display = 'flex';
  document.getElementById('cart-count').textContent = count + ' items';
  document.getElementById('cart-total').textContent = '₹' + total;
}

function openCart() {
  const modal = document.getElementById('cart-modal');
  modal.style.display = 'flex';
  const total = cart.reduce((s, i) => s + i.qty * i.rate, 0);
  document.getElementById('cart-content').innerHTML = `
    <h3>${labels[lang].cart}</h3>
    ${cart.map(i => `
      <div class="cart-row">
        <span>${i.item_name}</span>
        <div class="qty-ctrl">
          <button onclick="changeQty('${i.item_code}',-1)">−</button>
          <span>${i.qty}</span>
          <button onclick="changeQty('${i.item_code}',1)">+</button>
        </div>
        <span>₹${i.qty * i.rate}</span>
      </div>
    `).join('')}
    <div class="cart-total-row"><b>Total: ₹${total}</b></div>
  `;
}

function closeCart() { document.getElementById('cart-modal').style.display = 'none'; }

function changeQty(code, delta) {
  const item = cart.find(i => i.item_code === code);
  if (!item) return;
  item.qty += delta;
  if (item.qty <= 0) cart = cart.filter(i => i.item_code !== code);
  updateCartBar();
  openCart();
}

async function placeOrder() {
  if (!cart.length) return;
  document.getElementById('place-order-btn').textContent = 'Placing...';
  const res = await fetch('/api/method/restaurant_ai.restaurant_ai.api.ordering.place_table_order', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': getCsrfToken() },
    body: JSON.stringify({ table: TABLE, items: cart })
  });
  const data = await res.json();
  if (data.message?.success) {
    document.getElementById('app').innerHTML = `
      <div class="success-screen">
        <div class="check">✅</div>
        <h2>Order Placed!</h2>
        <p>Order #${data.message.order_id}</p>
        <p>Your food is being prepared. Enjoy!</p>
      </div>`;
  } else {
    alert('Order failed. Please call the waiter.');
    document.getElementById('place-order-btn').textContent = labels[lang].placeOrder;
  }
}

function getCsrfToken() {
  return document.cookie.split('; ').find(r => r.startsWith('csrf_token='))?.split('=')[1] || '';
}

document.addEventListener('DOMContentLoaded', init);
