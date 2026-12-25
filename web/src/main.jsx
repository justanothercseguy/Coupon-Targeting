import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter, Routes, Route } from 'react-router-dom'
import './index.css'
import Layout from './components/Layout.jsx'
import Dashboard from './pages/Dashboard.jsx'
import NewCustomer from './pages/NewCustomer.jsx'
import Plan from './pages/Plan.jsx'
import HowItWorks from './pages/HowItWorks.jsx'
import Shops from './pages/Shops.jsx'
import Results from './pages/Results.jsx'
import Login from './pages/Login.jsx'
import { useAuth } from './lib/api.js'

// Signed out: only the sign-in page. Keyed by owner so nothing from one account's
// session (shop list, plans) carries over to the next.
function App() {
  const auth = useAuth()
  if (!auth) return <Login />
  return (
    <HashRouter key={auth.name}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="new-customer" element={<NewCustomer />} />
          <Route path="plan" element={<Plan />} />
          <Route path="how-it-works" element={<HowItWorks />} />
          <Route path="shops" element={<Shops />} />
          <Route path="results" element={<Results />} />
        </Route>
      </Routes>
    </HashRouter>)
}

// HashRouter: works as static files on S3/CloudFront with no server rewrites.
createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>)
