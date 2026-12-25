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

// HashRouter: works as static files on S3/CloudFront with no server rewrites.
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <HashRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="new-customer" element={<NewCustomer />} />
          <Route path="plan" element={<Plan />} />
          <Route path="how-it-works" element={<HowItWorks />} />
          <Route path="shops" element={<Shops />} />
        </Route>
      </Routes>
    </HashRouter>
  </StrictMode>,
)
