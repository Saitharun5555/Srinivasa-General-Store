import { useEffect, useState } from 'react'
import axios from 'axios'
import {
  LayoutDashboard, Milk, ShoppingCart, CalendarClock, PauseCircle,
  ReceiptText, Users, Package, Truck, BarChart3, Settings, LogOut,
  CheckCircle2, Clock3, Search, Plus, Minus, Trash2, Upload, UserRound, KeyRound, Smartphone, X,
} from 'lucide-react'

const API_BASE = (import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://localhost:8000' : '')).replace(/\/$/, '')
const API = axios.create({ baseURL: API_BASE })
const assetUrl = path => path?.startsWith('http') ? path : `${API_BASE}${path || ''}`
const istDate = (offsetDays = 0) => {
  const date = new Date(new Date().toLocaleString('en-US', { timeZone: 'Asia/Kolkata' }))
  date.setDate(date.getDate() + offsetDays)
  return date.toLocaleDateString('en-CA')
}

function App() {
  const [session, setSession] = useState(() => {
    try { return JSON.parse(localStorage.getItem('srinivasa-session')) } catch { return null }
  })
  const [authReady, setAuthReady] = useState(() => !session?.access_token)

  if (session?.access_token) {
    API.defaults.headers.common.Authorization = `Bearer ${session.access_token}`
  } else {
    delete API.defaults.headers.common.Authorization
  }

  useEffect(() => {
    if (!session?.access_token) {
      setAuthReady(true)
      return
    }
    let active = true
    setAuthReady(false)
    API.get('/api/me').then(response => {
      if (!active) return
      const verifiedSession = {
        ...session,
        role: response.data.role,
        name: response.data.name || session.name,
      }
      if (verifiedSession.role !== session.role || verifiedSession.name !== session.name) {
        localStorage.setItem('srinivasa-session', JSON.stringify(verifiedSession))
        setSession(verifiedSession)
      }
    }).catch(error => {
      if (active && error.response?.status === 401) {
        localStorage.removeItem('srinivasa-session')
        setSession(null)
      }
    }).finally(() => {
      if (active) setAuthReady(true)
    })
    return () => { active = false }
  }, [session?.access_token])

  if (!authReady) return <div className="auth-loading"><div className="spinner" />Verifying your session...</div>
  if (!session) return <Login onLogin={setSession} />
  if (session.role === 'admin') return <AdminApp session={session} onLogout={() => { localStorage.removeItem('srinivasa-session'); setSession(null) }} />
  if (session.role === 'delivery_boy') return <DeliveryApp session={session} onLogout={() => { localStorage.removeItem('srinivasa-session'); setSession(null) }} />
  return <CustomerApp session={session} onLogout={() => { localStorage.removeItem('srinivasa-session'); setSession(null) }} />
}

function Login({ onLogin }) {
  const [role, setRole] = useState('customer')
  const [registerMode, setRegisterMode] = useState(false)
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [address, setAddress] = useState('')
  const [area, setArea] = useState('')
  const [landmark, setLandmark] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setLoading(true); setError('')
    try {
      if (registerMode) {
        if (role !== 'customer') throw new Error('Only customers can register')
        const response = await API.post('/api/auth/register', {
          name, phone, password, address, area, landmark,
        })
        const session = { ...response.data, name: response.data.name || name }
        localStorage.setItem('srinivasa-session', JSON.stringify(session))
        onLogin(session)
        return
      }
      const form = new FormData()
      form.set('username', phone)
      form.set('password', password)
      const endpoint = role === 'customer' ? '/api/auth/customer-login' : '/api/auth/login'
      const response = role === 'customer'
        ? await API.post(endpoint, { phone, password })
        : await API.post(endpoint, form)
      if (response.data.role !== role) throw new Error(`This account cannot use the ${role} login`)
      const session = { ...response.data, name: response.data.name || 'User' }
      localStorage.setItem('srinivasa-session', JSON.stringify(session))
      onLogin(session)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Login failed')
    } finally { setLoading(false) }
  }

  return (
    <main className="login-page">
      <section className="login-brand">
        <div className="brand-mark"><Milk size={30} /></div>
        <h1>Srinivasa<br />General Store</h1>
        <p>Fresh dairy, delivered every day.</p>
      </section>
      <section className="login-card">
        <div>
          <span className="eyebrow">{registerMode ? 'Create account' : 'Welcome back'}</span>
          <h2>{registerMode ? 'Customer registration' : 'Sign in to your account'}</h2>
        </div>
        <div className="role-switch">
          {[['customer', 'Customer'], ['admin', 'Admin'], ['delivery_boy', 'Delivery']].map(([key, label]) =>
            <button type="button" className={role === key ? 'active' : ''} onClick={() => setRole(key)} key={key}>{label}</button>
          )}
        </div>
        <form onSubmit={submit}>
          {registerMode && <>
            <label>Full name<input value={name} onChange={e => setName(e.target.value)} placeholder="Customer name" required /></label>
            <label>Address<textarea value={address} onChange={e => setAddress(e.target.value)} placeholder="House number and street" required /></label>
            <label>Area / locality<input value={area} onChange={e => setArea(e.target.value)} placeholder="Area or locality" required /></label>
            <label>Landmark (optional)<input value={landmark} onChange={e => setLandmark(e.target.value)} placeholder="Nearby landmark" /></label>
          </>}
          <label>Phone number<input value={phone} onChange={e => setPhone(e.target.value)} placeholder="Enter phone number" required /></label>
          <label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="Enter password" minLength={registerMode ? 6 : undefined} required /></label>
          {error && <div className="alert error">{error}</div>}
          <button className="primary-btn" disabled={loading}>{loading ? 'Please wait...' : registerMode ? 'Create customer account' : 'Sign in'}</button>
        </form>
        {role === 'customer' && <button type="button" className="link-btn" onClick={() => { setRegisterMode(v => !v); setError('') }}>
          {registerMode ? 'Already registered? Sign in' : 'New customer? Register here'}
        </button>}
      </section>
    </main>
  )
}

function Shell({ session, onLogout, title, items, active, setActive, children, mobile = false }) {
  const [passwordOpen, setPasswordOpen] = useState(false)
  const [phoneOpen, setPhoneOpen] = useState(false)
  const [passwords, setPasswords] = useState({ current_password: '', new_password: '', confirm_password: '' })
  const [phoneForm, setPhoneForm] = useState({ current_password: '', new_phone: '' })
  const [passwordMessage, setPasswordMessage] = useState('')
  const [passwordError, setPasswordError] = useState('')
  const [passwordSaving, setPasswordSaving] = useState(false)
  const [phoneMessage, setPhoneMessage] = useState('')
  const [phoneError, setPhoneError] = useState('')
  const [phoneSaving, setPhoneSaving] = useState(false)

  async function updatePassword(e) {
    e.preventDefault()
    setPasswordError('')
    setPasswordMessage('')
    if (passwords.new_password !== passwords.confirm_password) {
      setPasswordError('New password and confirmation do not match')
      return
    }
    setPasswordSaving(true)
    try {
      const response = await API.post('/api/auth/change-password', {
        current_password: passwords.current_password,
        new_password: passwords.new_password,
      })
      setPasswordMessage(response.data.message)
      setPasswords({ current_password: '', new_password: '', confirm_password: '' })
    } catch (error) {
      setPasswordError(error.response?.data?.detail || 'Unable to change password')
    } finally {
      setPasswordSaving(false)
    }
  }

  async function updatePhone(e) {
    e.preventDefault()
    setPhoneError('')
    setPhoneMessage('')
    setPhoneSaving(true)
    try {
      const response = await API.post('/api/auth/change-phone', phoneForm)
      setPhoneMessage(response.data.message)
      setPhoneForm({ current_password: '', new_phone: '' })
    } catch (error) {
      setPhoneError(error.response?.data?.detail || 'Unable to update mobile number')
    } finally {
      setPhoneSaving(false)
    }
  }

  return (
    <div className={`app-shell ${mobile ? 'mobile-shell' : ''}`}>
      <aside className="sidebar">
        <div className="sidebar-brand"><div className="brand-mark small"><Milk size={20} /></div><span>Srinivasa</span></div>
        <nav>{items.map(item =>
          <button key={item.key} className={active === item.key ? 'active' : ''} onClick={() => setActive(item.key)}>
            <item.icon size={19} /><span>{item.label}</span>
          </button>
        )}</nav>
        <button className="logout" onClick={onLogout}><LogOut size={18} /><span>Logout</span></button>
      </aside>
      <main className="main-area">
        <header className="topbar"><div><span className="eyebrow">{title}</span><h1>{items.find(i => i.key === active)?.label}</h1></div><div className="topbar-actions"><button className="secondary-btn password-trigger" onClick={() => { setPasswordOpen(true); setPasswordMessage(''); setPasswordError('') }}><KeyRound size={17} />Change password</button><button className="secondary-btn phone-trigger" onClick={() => { setPhoneOpen(true); setPhoneMessage(''); setPhoneError('') }}><Smartphone size={17} />Change mobile</button><div className="avatar">{session.name?.[0] || 'U'}</div></div></header>
        <div className="content">{children}</div>
      </main>
      {passwordOpen && <div className="modal-backdrop" onClick={() => setPasswordOpen(false)}>
        <form className="password-modal" onSubmit={updatePassword} onClick={e => e.stopPropagation()}>
          <div className="panel-head"><div><span className="eyebrow">Account security</span><h2>Change password</h2></div><button type="button" className="icon-btn" aria-label="Close" onClick={() => setPasswordOpen(false)}><X size={18} /></button></div>
          <label>Current password<input type="password" autoComplete="current-password" value={passwords.current_password} onChange={e => setPasswords({ ...passwords, current_password: e.target.value })} required /></label>
          <label>New password<input type="password" autoComplete="new-password" minLength={8} value={passwords.new_password} onChange={e => setPasswords({ ...passwords, new_password: e.target.value })} required /></label>
          <label>Confirm new password<input type="password" autoComplete="new-password" minLength={8} value={passwords.confirm_password} onChange={e => setPasswords({ ...passwords, confirm_password: e.target.value })} required /></label>
          {passwordError && <div className="alert error">{passwordError}</div>}
          {passwordMessage && <div className="alert success">{passwordMessage}</div>}
          <button className="primary-btn" disabled={passwordSaving}>{passwordSaving ? 'Updating...' : 'Update password'}</button>
        </form>
      </div>}
      {phoneOpen && <div className="modal-backdrop" onClick={() => setPhoneOpen(false)}>
        <form className="password-modal" onSubmit={updatePhone} onClick={e => e.stopPropagation()}>
          <div className="panel-head"><div><span className="eyebrow">Account details</span><h2>Change mobile number</h2></div><button type="button" className="icon-btn" aria-label="Close" onClick={() => setPhoneOpen(false)}><X size={18} /></button></div>
          <label>New mobile number<input type="tel" autoComplete="tel" value={phoneForm.new_phone} onChange={e => setPhoneForm({ ...phoneForm, new_phone: e.target.value })} minLength={7} maxLength={20} required /></label>
          <label>Confirm with your password<input type="password" autoComplete="current-password" value={phoneForm.current_password} onChange={e => setPhoneForm({ ...phoneForm, current_password: e.target.value })} required /></label>
          {phoneError && <div className="alert error">{phoneError}</div>}
          {phoneMessage && <div className="alert success">{phoneMessage}</div>}
          <button className="primary-btn" disabled={phoneSaving}>{phoneSaving ? 'Updating...' : 'Update mobile number'}</button>
        </form>
      </div>}
    </div>
  )
}

function CustomerApp({ session, onLogout }) {
  const [active, setActive] = useState('home')
  const [products, setProducts] = useState([])
  const [cart, setCart] = useState({})
  const [subscription, setSubscription] = useState([])
  const [bills, setBills] = useState([])
  const [pauses, setPauses] = useState([])
  const [orderInfo, setOrderInfo] = useState(null)
  const [qr, setQr] = useState(null)
  const [notice, setNotice] = useState('')
  const [pause, setPause] = useState({ start_date: '', end_date: '', reason: '' })
  const [additional, setAdditional] = useState({ delivery_date: '', text: '', recurring: false, special_instructions: '' })

  useEffect(() => { load() }, [])
  async function load() {
    const [p, s, b, ps, oi, q] = await Promise.all([
      API.get('/api/products'), API.get('/api/customer/subscription'), API.get('/api/customer/bills'),
      API.get('/api/customer/pauses'), API.get('/api/customer/orders'), API.get('/api/customer/upi-qr'),
    ])
    setProducts(p.data); setSubscription(s.data.items || []); setBills(b.data)
    setPauses(ps.data); setOrderInfo(oi.data); setQr(q.data.qr_path)
  }

  function addToCart(product) {
    setCart(c => ({ ...c, [product.id]: { ...product, quantity: (c[product.id]?.quantity || 0) + 1 } }))
    setNotice(`${product.name} added to your cart`)
  }

  async function saveSubscription() {
    const items = Object.values(cart).map(item => ({ product_id: item.id, quantity: item.quantity }))
    await API.put('/api/customer/orders/tomorrow', { items })
    setNotice('Tomorrow\'s order updated successfully')
  }

  async function requestPause(e) {
    e.preventDefault()
    await API.post('/api/customer/pauses', pause)
    setNotice('Pause request submitted')
    setActive('pause')
    load()
  }

  async function submitAdditional(e) {
    e.preventDefault()
    const form = new FormData()
    Object.entries(additional).forEach(([key, value]) => form.set(key, String(value)))
    await API.post('/api/customer/additional-requests', form)
    setNotice('Additional request saved')
  }

  const items = [
    { key: 'home', label: 'Home', icon: LayoutDashboard }, { key: 'catalogue', label: 'Products', icon: Milk },
    { key: 'cart', label: 'My Cart', icon: ShoppingCart }, { key: 'pause', label: 'Pause Delivery', icon: PauseCircle },
    { key: 'bills', label: 'Monthly Bills', icon: ReceiptText }, { key: 'profile', label: 'Profile', icon: UserRound },
  ]

  return (
    <Shell session={session} onLogout={onLogout} title="Customer Portal" items={items} active={active} setActive={setActive}>
      {notice && <div className="toast" onClick={() => setNotice('')}><CheckCircle2 size={18} />{notice}</div>}
      {active === 'home' && (
        <div>
          <div className="welcome-card"><div><span>Good morning</span><h2>Fresh deliveries, on schedule.</h2><p>{orderInfo?.can_modify ? 'You can still change tomorrow’s order.' : 'Tomorrow’s order is locked.'}</p></div><Milk size={70} /></div>
          <div className="stat-grid">
            <Stat label="Tomorrow's order" value={orderInfo?.locked ? 'Locked' : 'Draft'} icon={CalendarClock} />
            <Stat label="Current month" value={bills[0]?.total ? `₹${bills[0].total.toFixed(0)}` : '₹0'} icon={ReceiptText} />
            <Stat label="Payment status" value={bills[0]?.status || 'Pending'} icon={CheckCircle2} />
          </div>
        </div>
      )}
      {active === 'catalogue' && <div className="product-grid">{products.map(p => <ProductCard key={p.id} product={p} onAdd={() => addToCart(p)} />)}</div>}
      {active === 'cart' && (
        <div className="panel">
          <div className="panel-head"><div><span className="eyebrow">Tomorrow's order</span><h2>Your cart</h2></div><span className="badge">{orderInfo?.locked ? 'Locked' : 'Editable'}</span></div>
          {Object.values(cart).length === 0 ? <Empty icon={ShoppingCart} text="Your cart is empty" /> : Object.values(cart).map(item =>
            <div className="cart-row" key={item.id}>
              <div className="cart-thumb"><Milk size={24} /></div><div><strong>{item.name}</strong><span>₹{item.price} / {item.unit}</span></div>
              <div className="quantity"><button onClick={() => setCart(c => ({ ...c, [item.id]: { ...item, quantity: Math.max(1, item.quantity - 1) } }))}><Minus size={15} /></button><b>{item.quantity}</b><button onClick={() => setCart(c => ({ ...c, [item.id]: { ...item, quantity: item.quantity + 1 } }))}><Plus size={15} /></button></div>
              <button className="icon-btn" onClick={() => setCart(c => { const next = { ...c }; delete next[item.id]; return next })}><Trash2 size={17} /></button>
            </div>
          )}
          {Object.values(cart).length > 0 && <button className="primary-btn" disabled={!orderInfo?.can_modify} onClick={saveSubscription}>Save tomorrow's order</button>}
          {orderInfo?.locked && <p className="muted">Orders are locked at 7:45 PM IST.</p>}
        </div>
      )}
      {active === 'pause' && (
        <div className="two-column">
          <form className="panel form" onSubmit={requestPause}>
            <h2>Request a delivery pause</h2>
            <label>Start date<input type="date" value={pause.start_date} onChange={e => setPause({...pause, start_date: e.target.value})} required /></label>
            <label>End date<input type="date" value={pause.end_date} onChange={e => setPause({...pause, end_date: e.target.value})} required /></label>
            <label>Reason<textarea value={pause.reason} onChange={e => setPause({...pause, reason: e.target.value})} /></label>
            <button className="primary-btn">Submit request</button>
          </form>
          <div className="panel"><h2>Pause requests</h2>{pauses.map(p => <div className="list-row" key={p.id}><div><strong>{p.start_date} to {p.end_date}</strong><small>{p.reason}</small></div><span className={`badge ${p.status}`}>{p.status}</span></div>)}</div>
        </div>
      )}
      {active === 'bills' && (
        <div className="two-column">
          <div className="panel"><h2>Monthly bills</h2>{bills.map(b => <div className="bill-row" key={b.id}><div><strong>{b.month}</strong><small>{b.status}</small></div><b>₹{b.total.toFixed(2)}</b></div>)}</div>
          <div className="panel qr-panel"><h2>Pay by UPI</h2>{qr ? <img src={assetUrl(qr)} alt="UPI QR" /> : <Empty icon={ReceiptText} text="No QR uploaded" />}<p>Payment is confirmed manually by the store.</p></div>
        </div>
      )}
      {active === 'profile' && (
        <div className="two-column">
          <form className="panel form" onSubmit={submitAdditional}>
            <h2>Additional delivery request</h2>
            <label>Delivery date<input type="date" value={additional.delivery_date} onChange={e => setAdditional({...additional, delivery_date: e.target.value})} required /></label>
            <label>Additional products<textarea value={additional.text} onChange={e => setAdditional({...additional, text: e.target.value})} placeholder="2 curd packets, 500g paneer" required /></label>
            <label>Special instructions<textarea value={additional.special_instructions} onChange={e => setAdditional({...additional, special_instructions: e.target.value})} /></label>
            <label className="check-label"><input type="checkbox" checked={additional.recurring} onChange={e => setAdditional({...additional, recurring: e.target.checked})} />Request recurring additional products</label>
            <button className="primary-btn">Save request</button>
          </form>
          <div className="panel"><h2>Account</h2><div className="profile"><div className="avatar large">{session.name?.[0] || 'C'}</div><div><strong>{session.name}</strong><p>Customer account</p></div></div></div>
        </div>
      )}
    </Shell>
  )
}

function AdminApp({ session, onLogout }) {
  const [active, setActive] = useState('overview')
  const [overview, setOverview] = useState({})
  const [products, setProducts] = useState([])
  const [categories, setCategories] = useState([])
  const [productFormOpen, setProductFormOpen] = useState(false)
  const [productImage, setProductImage] = useState(null)
  const [productDraft, setProductDraft] = useState({
    name: '', description: '', category_id: '', price: '', unit: 'packet',
    packet_size: '', stock: 0, active: true,
  })
  const [customers, setCustomers] = useState([])
  const [pauses, setPauses] = useState([])
  const [bills, setBills] = useState([])
  const [orders, setOrders] = useState([])
  const [deliveryBoys, setDeliveryBoys] = useState([])
  const [deliveryStatus, setDeliveryStatus] = useState([])
  const [deliveryDate, setDeliveryDate] = useState(() => istDate())
  const [orderDate, setOrderDate] = useState(() => istDate(1))
  const [newCustomer, setNewCustomer] = useState({ name: '', phone: '', password: '', address: '', area: '', landmark: '', delivery_boy_id: '' })
  const [newDeliveryBoy, setNewDeliveryBoy] = useState({ name: '', phone: '', password: '', area: '' })
  const [notice, setNotice] = useState('')

  async function load() {
    const results = await Promise.allSettled([
        API.get('/api/admin/overview'), API.get('/api/products'), API.get('/api/admin/customers'),
        API.get('/api/admin/pauses'), API.get('/api/admin/bills'), API.get('/api/admin/orders', { params: { delivery_date: orderDate } }),
        API.get('/api/admin/delivery-boys'), API.get('/api/admin/delivery-status', { params: { delivery_date: deliveryDate } }),
        API.get('/api/categories'),
    ])
    const setters = [
      setOverview, setProducts, setCustomers, setPauses, setBills,
      setOrders, setDeliveryBoys, setDeliveryStatus, setCategories,
    ]
    const labels = ['overview', 'products', 'customers', 'pause requests', 'bills', 'orders', 'delivery boys', 'delivery status', 'categories']
    const errors = []
    results.forEach((result, index) => {
      if (result.status === 'fulfilled') setters[index](result.value.data)
      else errors.push(`${labels[index]}: ${result.reason.response?.data?.detail || result.reason.message}`)
    })
    if (errors.length) setNotice(errors.join(' · '))
  }

  useEffect(() => { load() }, [deliveryDate, orderDate])

  useEffect(() => {
    if (active !== 'orders' && active !== 'delivery-status') return undefined
    const refresh = async () => {
      try {
        if (active === 'orders') {
          const response = await API.get('/api/admin/orders', { params: { delivery_date: orderDate } })
          setOrders(response.data)
        } else {
          const response = await API.get('/api/admin/delivery-status', { params: { delivery_date: deliveryDate } })
          setDeliveryStatus(response.data)
        }
      } catch (err) {
        setNotice(err.response?.data?.detail || 'Unable to refresh delivery status')
      }
    }
    refresh()
    const timer = window.setInterval(refresh, 5000)
    window.addEventListener('focus', refresh)
    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible') refresh()
    }
    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [active, orderDate, deliveryDate])

  async function toggleProduct(product) {
    try {
      await API.put(`/api/admin/products/${product.id}`, { ...product, active: !product.active })
      await load()
    } catch (err) {
      setNotice(err.response?.data?.detail || 'Unable to update product')
    }
  }

  async function uploadProductImage(productId, image) {
    if (!image) return
    const form = new FormData()
    form.append('image', image)
    await API.post(`/api/admin/products/${productId}/image`, form)
  }

  async function createProduct(e) {
    e.preventDefault()
    try {
      const payload = {
        ...productDraft,
        category_id: Number(productDraft.category_id),
        price: Number(productDraft.price),
        stock: Number(productDraft.stock || 0),
      }
      const response = await API.post('/api/admin/products', payload)
      let successMessage = 'Product added to the catalogue'
      if (productImage) {
        try {
          await uploadProductImage(response.data.id, productImage)
        } catch (imageError) {
          successMessage = `Product added, but image upload failed: ${imageError.response?.data?.detail || imageError.message}`
        }
      }
      setNotice(successMessage)
      setProductDraft({ name: '', description: '', category_id: '', price: '', unit: 'packet', packet_size: '', stock: 0, active: true })
      setProductImage(null)
      setProductFormOpen(false)
      await load()
    } catch (err) {
      setNotice(err.response?.data?.detail || 'Product could not be saved')
    }
  }

  async function replaceProductImage(product, image) {
    try {
      await uploadProductImage(product.id, image)
      setNotice(`${product.name} image updated`)
      await load()
    } catch (err) {
      setNotice(err.response?.data?.detail || 'Product image could not be uploaded')
    }
  }

  async function removeProduct(product) {
    if (!window.confirm(`Remove "${product.name}" from the catalogue?`)) return
    try {
      const response = await API.delete(`/api/admin/products/${product.id}`)
      setNotice(response.data.message)
      load()
    } catch (err) {
      setNotice(err.response?.data?.detail || 'Unable to remove product')
    }
  }

  async function pauseAction(id, action) {
    await API.post(`/api/admin/pauses/${id}/${action}`)
    load()
  }

  async function generateOrders() {
    await API.post('/api/admin/orders/generate')
    await API.post('/api/admin/deliveries/generate')
    setNotice('Daily orders and delivery checklist generated')
    load()
  }

  async function generateBills() {
    await API.post('/api/admin/billing/generate')
    setNotice('Monthly bill generated')
    load()
  }

  async function createCustomer(e) {
    e.preventDefault()
    await API.post('/api/admin/customers', {
      ...newCustomer,
      delivery_boy_id: newCustomer.delivery_boy_id ? Number(newCustomer.delivery_boy_id) : null,
    })
    setNotice('Customer account created')
    setNewCustomer({ name: '', phone: '', password: '', address: '', area: '', landmark: '', delivery_boy_id: '' })
    load()
  }

  async function createDeliveryBoy(e) {
    e.preventDefault()
    const form = new FormData()
    Object.entries(newDeliveryBoy).forEach(([key, value]) => form.set(key, value))
    await API.post('/api/admin/delivery-boys', form)
    setNotice('Delivery boy account created')
    setNewDeliveryBoy({ name: '', phone: '', password: '', area: '' })
    load()
  }

  async function removeDeliveryBoy(boy) {
    if (!window.confirm(`Remove ${boy.name}'s delivery account? Pending orders will be reassigned if another active rider is available, and delivery history will be kept.`)) return
    try {
      const response = await API.delete(`/api/admin/delivery-boys/${boy.id}`)
      setNotice(response.data.message)
      await load()
    } catch (err) {
      setNotice(err.response?.data?.detail || 'Unable to remove delivery boy')
    }
  }

  async function assignOrder(order, deliveryBoyId) {
    if (!deliveryBoyId) return
    try {
      await API.post('/api/admin/orders/assign', {
        customer_id: order.customer_id,
        delivery_date: orderDate,
        delivery_boy_id: Number(deliveryBoyId),
      })
      setNotice(`Order assigned to ${deliveryBoys.find(boy => boy.id === Number(deliveryBoyId))?.name || 'delivery boy'}`)
      await load()
    } catch (err) {
      setNotice(err.response?.data?.detail || 'Unable to assign order')
    }
  }

  const items = [
    { key: 'overview', label: 'Overview', icon: LayoutDashboard }, { key: 'customers', label: 'Customers', icon: Users },
    { key: 'delivery-boys', label: 'Delivery Boys', icon: Truck }, { key: 'delivery-status', label: 'Delivery Status', icon: CheckCircle2 },
    { key: 'products', label: 'Products', icon: Package }, { key: 'orders', label: 'Daily Orders', icon: CalendarClock },
    { key: 'pauses', label: 'Pause Requests', icon: PauseCircle }, { key: 'billing', label: 'Billing', icon: ReceiptText },
    { key: 'reports', label: 'Reports', icon: BarChart3 }, { key: 'settings', label: 'Store Settings', icon: Settings },
  ]

  return (
    <Shell session={session} onLogout={onLogout} title="Admin Workspace" items={items} active={active} setActive={setActive}>
      {notice && <div className="toast" onClick={() => setNotice('')}><CheckCircle2 size={18} />{notice}</div>}
      {active === 'overview' && (
        <div>
          <div className="stat-grid admin-stats">
            <Stat label="Total customers" value={overview.total_customers || 0} icon={Users} />
            <Stat label="Active customers" value={overview.active_customers || 0} icon={CheckCircle2} />
            <Stat label="Total products" value={overview.total_products || 0} icon={Package} />
            <Stat label="Today's deliveries" value={overview.todays_deliveries || 0} icon={Truck} />
            <Stat label="Completed" value={overview.completed_deliveries || 0} icon={CheckCircle2} />
            <Stat label="Outstanding" value={`₹${overview.monthly_outstanding?.toFixed(0) || 0}`} icon={ReceiptText} />
          </div>
          <div className="action-row"><button className="primary-btn" onClick={generateOrders}><CalendarClock size={18} />Generate today's deliveries</button><button className="secondary-btn" onClick={generateBills}>Generate monthly bills</button></div>
        </div>
      )}
      {active === 'customers' && (
        <div className="two-column">
          <form className="panel form" onSubmit={createCustomer}>
            <h2>Add customer</h2>
            <label>Full name<input value={newCustomer.name} onChange={e => setNewCustomer({...newCustomer, name: e.target.value})} required /></label>
            <label>Phone number<input value={newCustomer.phone} onChange={e => setNewCustomer({...newCustomer, phone: e.target.value})} required /></label>
            <label>Login password<input type="password" value={newCustomer.password} onChange={e => setNewCustomer({...newCustomer, password: e.target.value})} minLength="6" required /></label>
            <label>Address<textarea value={newCustomer.address} onChange={e => setNewCustomer({...newCustomer, address: e.target.value})} required /></label>
            <label>Area<input value={newCustomer.area} onChange={e => setNewCustomer({...newCustomer, area: e.target.value})} required /></label>
            <label>Landmark<input value={newCustomer.landmark} onChange={e => setNewCustomer({...newCustomer, landmark: e.target.value})} /></label>
            <label>Assigned delivery boy<select value={newCustomer.delivery_boy_id} onChange={e => setNewCustomer({...newCustomer, delivery_boy_id: e.target.value})}><option value="">Unassigned</option>{deliveryBoys.filter(b => b.active).map(b => <option value={b.id} key={b.id}>{b.name}</option>)}</select></label>
            <button className="primary-btn">Create customer</button>
          </form>
          <div><AdminTable headers={['Customer', 'Phone', 'Area', 'Delivery boy', 'Status']} rows={customers.map(c => [c.name, c.phone, c.area, c.delivery_boy_name || 'Unassigned', c.active ? 'Active' : 'Inactive'])} /></div>
        </div>
      )}
      {active === 'delivery-boys' && (
        <div className="two-column">
          <form className="panel form" onSubmit={createDeliveryBoy}>
            <h2>Add delivery boy</h2>
            <label>Full name<input value={newDeliveryBoy.name} onChange={e => setNewDeliveryBoy({...newDeliveryBoy, name: e.target.value})} required /></label>
            <label>Login phone number<input value={newDeliveryBoy.phone} onChange={e => setNewDeliveryBoy({...newDeliveryBoy, phone: e.target.value})} required /></label>
            <label>Login password<input type="password" value={newDeliveryBoy.password} onChange={e => setNewDeliveryBoy({...newDeliveryBoy, password: e.target.value})} minLength="6" required /></label>
            <label>Assigned area<input value={newDeliveryBoy.area} onChange={e => setNewDeliveryBoy({...newDeliveryBoy, area: e.target.value})} /></label>
            <button className="primary-btn">Create delivery login</button>
          </form>
          <div><AdminTable headers={['Name', 'Login phone', 'Area', 'Status', 'Action']} rows={deliveryBoys.map(b => [
            b.name, b.phone, b.area || '-', b.active ? 'Active' : 'Removed',
            b.active ? <button className="delete-btn" title="Remove delivery boy" aria-label={`Remove ${b.name}`} onClick={() => removeDeliveryBoy(b)}><Trash2 size={17} /></button> : '—',
          ])} /></div>
        </div>
      )}
      {active === 'delivery-status' && (
        <div className="panel">
          <div className="panel-head"><h2>Customer delivery status</h2><div className="inline-actions"><button className="secondary-btn" onClick={() => setDeliveryDate(istDate())}>Today</button><button className="secondary-btn" onClick={() => setDeliveryDate(istDate(1))}>Tomorrow</button><input type="date" value={deliveryDate} onChange={e => setDeliveryDate(e.target.value)} /></div></div>
          <AdminTable headers={['Customer', 'Delivery boy', 'Area', 'Products', 'Extra products', 'Status', 'Completed']} rows={deliveryStatus.map(d => [
            d.customer_name, d.delivery_boy_name ? `${d.delivery_boy_name} (${d.delivery_boy_phone})` : 'Unassigned',
            d.area,
            d.items?.map(i => `${i.name} × ${i.quantity}${i.delivered_quantity > 0 ? ` (delivered ${i.delivered_quantity})` : ''}`).join(', ') || '—',
            d.additional_products || '—',
            d.delivery_status, d.completed_at ? new Date(d.completed_at).toLocaleString() : '-',
          ])} />
        </div>
      )}
      {active === 'products' && <div className="panel">
        <div className="panel-head"><h2>Product catalogue</h2><button className="secondary-btn" onClick={() => setProductFormOpen(open => !open)}><Plus size={17} />{productFormOpen ? 'Cancel' : 'Add product'}</button></div>
        {productFormOpen && <form className="product-form" onSubmit={createProduct}>
          <label>Product name<input value={productDraft.name} onChange={e => setProductDraft({ ...productDraft, name: e.target.value })} required /></label>
          <label>Category<select value={productDraft.category_id} onChange={e => setProductDraft({ ...productDraft, category_id: e.target.value })} required><option value="">Select category</option>{categories.map(category => <option value={category.id} key={category.id}>{category.name}</option>)}</select></label>
          <label>Price (₹)<input type="number" step="0.01" min="0.01" value={productDraft.price} onChange={e => setProductDraft({ ...productDraft, price: e.target.value })} required /></label>
          <label>Unit<input value={productDraft.unit} onChange={e => setProductDraft({ ...productDraft, unit: e.target.value })} placeholder="packet, litre, kg" required /></label>
          <label>Packet size<input value={productDraft.packet_size} onChange={e => setProductDraft({ ...productDraft, packet_size: e.target.value })} /></label>
          <label>Stock<input type="number" min="0" step="0.01" value={productDraft.stock} onChange={e => setProductDraft({ ...productDraft, stock: e.target.value })} /></label>
          <label className="product-description">Description<textarea value={productDraft.description} onChange={e => setProductDraft({ ...productDraft, description: e.target.value })} /></label>
          <label className="product-image-input">Product image<input type="file" accept="image/jpeg,image/png,image/webp" onChange={e => setProductImage(e.target.files?.[0] || null)} /></label>
          <button className="primary-btn">Save product</button>
        </form>}
        <div className="product-table">{products.map(p => <div className="product-table-row" key={p.id}>
          <div className="cart-thumb">{p.image_path ? <img className="admin-product-image" src={assetUrl(p.image_path)} alt={p.name} /> : <Milk size={21} />}</div>
          <div><strong>{p.name}</strong><small>{p.category}</small></div><b>₹{p.price}</b><span>{p.unit}</span>
          <label className="upload-control" title="Upload or replace product image"><Upload size={15} /><input type="file" accept="image/jpeg,image/png,image/webp" onChange={e => { const image = e.target.files?.[0]; e.target.value = ''; if (image) replaceProductImage(p, image) }} /></label>
          <button className={`switch ${p.active ? 'on' : ''}`} onClick={() => toggleProduct(p)}>{p.active ? 'Active' : 'Inactive'}</button>
          <button className="delete-btn" title="Delete product" aria-label={`Delete ${p.name}`} onClick={() => removeProduct(p)}><Trash2 size={17} /></button>
        </div>)}</div>
      </div>}
      {active === 'orders' && (
        <div className="panel">
          <div className="panel-head"><h2>Customer orders</h2><div className="inline-actions"><button className="secondary-btn" onClick={() => setOrderDate(istDate())}>Today</button><button className="secondary-btn" onClick={() => setOrderDate(istDate(1))}>Tomorrow</button><input type="date" value={orderDate} onChange={e => setOrderDate(e.target.value)} /></div></div>
          <AdminTable
            headers={['Customer', 'Address', 'Phone', 'Products', 'Extra products', 'Delivery boy', 'Delivery status']}
            rows={orders.map(o => [
              o.customer_name,
              o.address,
              o.phone,
              o.items.length ? o.items.map(i => `${i.name} × ${i.quantity}${i.delivered_quantity !== null && i.delivered_quantity !== undefined ? ` (delivered ${i.delivered_quantity})` : ''}`).join(', ') : 'No regular products',
              o.additional_products || '—',
              <select className="assignment-select" aria-label={`Assign ${o.customer_name}'s order`} value={o.delivery_boy_id || ''} disabled={!o.order_id || o.status !== 'locked' || o.delivery_status === 'completed'} onChange={e => assignOrder(o, e.target.value)}>
                <option value="" disabled>{o.delivery_boy_name || 'Select rider'}</option>
                {deliveryBoys.filter(boy => boy.id === o.delivery_boy_id && !boy.active).map(boy => <option value={boy.id} key={boy.id} disabled>{boy.name} (removed)</option>)}
                {deliveryBoys.filter(boy => boy.active).map(boy => <option value={boy.id} key={boy.id}>{boy.name}</option>)}
              </select>,
              o.delivery_status || o.status,
            ])}
          />
        </div>
      )}
      {active === 'pauses' && <div className="panel">{pauses.map(p => <div className="list-row" key={p.id}><div><strong>{p.customer_name}</strong><small>{p.start_date} to {p.end_date} · {p.reason}</small></div>{p.status === 'pending' ? <div className="inline-actions"><button className="secondary-btn" onClick={() => pauseAction(p.id, 'approve')}>Approve</button><button className="icon-btn" onClick={() => pauseAction(p.id, 'reject')}>Reject</button></div> : <span className={`badge ${p.status}`}>{p.status}</span>}</div>)}</div>}
      {active === 'billing' && <AdminTable headers={['Customer', 'Month', 'Milk', 'Delivery', 'Total', 'Status']} rows={bills.map(b => [b.customer_name, b.month, `₹${b.milk_amount}`, `₹${b.delivery_charge}`, `₹${b.total}`, b.status])} />}
      {active === 'reports' && <div className="panel"><h2>Monthly report</h2><div className="stat-grid"><Stat label="Billed" value={`₹${overview.monthly_billed?.toFixed(0) || 0}`} icon={ReceiptText} /><Stat label="Paid" value={`₹${overview.monthly_paid?.toFixed(0) || 0}`} icon={CheckCircle2} /><Stat label="Outstanding" value={`₹${overview.monthly_outstanding?.toFixed(0) || 0}`} icon={Clock3} /></div></div>}
      {active === 'settings' && <div className="panel form"><h2>Store settings</h2><label>UPI QR image<input type="file" accept="image/*" onChange={async e => { const form = new FormData(); form.append('qr', e.target.files[0]); await API.post('/api/admin/upi-qr', form); setNotice('UPI QR updated') }} /></label><label>Default delivery charge<input type="number" defaultValue="70" /></label></div>}
    </Shell>
  )
}

function DeliveryApp({ session, onLogout }) {
  const [active, setActive] = useState('deliveries')
  const [deliveries, setDeliveries] = useState([])
  const [date, setDate] = useState(() => istDate())
  const [checkedUpcoming, setCheckedUpcoming] = useState(false)
  const [search, setSearch] = useState('')
  const [notice, setNotice] = useState('')
  const [loadError, setLoadError] = useState('')

  async function load() {
    try {
      const response = await API.get('/api/delivery/checklist', { params: { delivery_date: date } })
      if (active === 'deliveries' && !checkedUpcoming && date === istDate()) {
        setCheckedUpcoming(true)
        if (response.data.length === 0) {
          const tomorrow = istDate(1)
          const upcoming = await API.get('/api/delivery/checklist', { params: { delivery_date: tomorrow } })
          if (upcoming.data.length > 0) {
            setDate(tomorrow)
            return
          }
        }
      }
      setLoadError('')
      setDeliveries(current => response.data.map(incoming => {
        const previous = current.find(item => item.id === incoming.id)
        if (!previous || previous.status === 'completed' || incoming.status === 'completed') return incoming
        return {
          ...incoming,
          items: incoming.items.map(item => {
            const previousItem = previous.items.find(old => old.product_id === item.product_id)
            return previousItem ? { ...item, delivered_quantity: previousItem.delivered_quantity } : item
          }),
        }
      }))
    } catch (error) {
      setLoadError(error.response?.data?.detail || 'Unable to load assigned deliveries')
    }
  }
  useEffect(() => {
    load()
    const timer = window.setInterval(load, 5000)
    return () => window.clearInterval(timer)
  }, [date, checkedUpcoming, active])

  async function complete(delivery) {
    const items = delivery.items.map(i => ({ product_id: i.product_id, delivered_quantity: i.delivered_quantity }))
    await API.post(`/api/delivery/${delivery.id}/complete`, { items })
    setNotice('Delivery marked completed')
    await load()
  }

  async function startChecklist(delivery) {
    const response = await API.post(`/api/delivery/${delivery.id}/start`)
    setDeliveries(current => current.map(item => item.id === delivery.id ? { ...item, status: response.data.status } : item))
  }

  const items = [
    { key: 'deliveries', label: 'Daily Checklist', icon: Truck },
    { key: 'history', label: 'Delivery History', icon: CalendarClock },
  ]
  const tabDeliveries = deliveries.filter(delivery =>
    active === 'history' ? delivery.status === 'completed' : delivery.status !== 'completed'
  )
  const filtered = tabDeliveries.filter(d =>
    d.customer_name.toLowerCase().includes(search.toLowerCase())
    || d.address.toLowerCase().includes(search.toLowerCase())
  )
  const completed = deliveries.filter(d => d.status === 'completed').length
  const pending = deliveries.length - completed

  return (
    <Shell session={session} onLogout={onLogout} title="Delivery Dashboard" items={items} active={active} setActive={setActive} mobile>
      {notice && <div className="toast" onClick={() => setNotice('')}><CheckCircle2 size={18} />{notice}</div>}
      {loadError && <div className="alert error">{loadError}</div>}
      <div className="delivery-toolbar"><div className="inline-actions"><button className="secondary-btn" onClick={() => setDate(istDate())}>Today</button><button className="secondary-btn" onClick={() => setDate(istDate(1))}>Tomorrow</button><input type="date" value={date} onChange={e => setDate(e.target.value)} /></div><label className="search"><Search size={17} /><input placeholder="Search customer" value={search} onChange={e => setSearch(e.target.value)} /></label></div>
      <div className="delivery-progress"><div><b>{active === 'history' ? `${completed} delivered` : `${pending} pending`}</b><span>{completed}/{deliveries.length} delivered</span></div><div className="progress"><div style={{ width: `${deliveries.length ? completed / deliveries.length * 100 : 0}%` }} /></div></div>
      <div className="delivery-list">{filtered.length === 0 ? <Empty icon={Truck} text={deliveries.length ? (active === 'history' ? 'No completed deliveries for this date' : 'All deliveries for this date are completed') : 'No deliveries assigned for this date'} /> : filtered.map(delivery => <div className="delivery-card" key={delivery.id}>
        <div className="delivery-head"><div><span className={`status-dot ${delivery.status}`} /><h2>{delivery.customer_name}</h2><p>{delivery.address} · {delivery.phone}</p></div><span className={`badge ${delivery.status}`}>{delivery.status}</span></div>
        {delivery.items.map(item => <div className="delivery-item" key={item.product_id}><div><strong>{item.name}</strong><small>Ordered: {item.ordered_quantity} {item.unit}</small></div><input type="number" min="0" step="0.01" disabled={delivery.is_future || delivery.status === 'completed'} value={item.delivered_quantity} onChange={e => setDeliveries(list => list.map(d => d.id === delivery.id ? {...d, items: d.items.map(i => i.product_id === item.product_id ? {...i, delivered_quantity: Number(e.target.value)} : i)} : d))} /></div>)}
        {delivery.additional_products && <p className="instruction"><b>Additional:</b> {delivery.additional_products}</p>}
        {delivery.special_instructions && <p className="instruction"><b>Instructions:</b> {delivery.special_instructions}</p>}
        {delivery.is_future
          ? <button className="secondary-btn checklist-btn" disabled>Scheduled for {delivery.delivery_date}</button>
          : delivery.status === 'pending'
          ? <button className="secondary-btn checklist-btn" onClick={() => startChecklist(delivery)}><CheckCircle2 size={17} />Start checklist</button>
          : <button className="primary-btn" disabled={delivery.status === 'completed'} onClick={() => complete(delivery)}>{delivery.status === 'completed' ? 'Completed' : 'Mark delivery completed'}</button>}
      </div>)}</div>
    </Shell>
  )
}

function Stat({ label, value, icon: Icon }) {
  return <div className="stat-card"><div className="stat-icon"><Icon size={20} /></div><div><span>{label}</span><strong>{value}</strong></div></div>
}
function ProductCard({ product, onAdd }) {
  const [added, setAdded] = useState(false)
  function handleAdd() {
    onAdd()
    setAdded(true)
    window.setTimeout(() => setAdded(false), 900)
  }
  return <div className={`product-card ${added ? 'product-added' : ''}`}><div className="product-image">{product.image_path ? <img src={assetUrl(product.image_path)} alt={product.name} /> : <Milk size={48} />}</div><div className="product-info"><span>{product.category}</span><h3>{product.name}</h3><p>{product.description || 'Fresh and quality assured'}</p><div><b>₹{product.price}</b><small>/ {product.unit}</small><button className={added ? 'added' : ''} onClick={handleAdd} aria-label={`Add ${product.name}`}>{added ? <CheckCircle2 size={17} /> : <Plus size={17} />}</button></div></div></div>
}
function Empty({ icon: Icon, text }) { return <div className="empty"><Icon size={32} /><p>{text}</p></div> }
function AdminTable({ headers, rows }) {
  return <div className="table-wrap"><table><thead><tr>{headers.map(h => <th key={h}>{h}</th>)}</tr></thead><tbody>{rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>)}</tbody></table>{rows.length === 0 && <Empty icon={Package} text="No records found" />}</div>
}

export default App
