import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter, Routes, Route } from 'react-router-dom'
import './index.css'
import Layout from './components/Layout.jsx'
import Dashboard from './pages/Dashboard.jsx'
import NewCustomer from './pages/NewCustomer.jsx'
import Replay from './pages/Replay.jsx'
import BeatModel from './pages/BeatModel.jsx'
import Score from './pages/Score.jsx'
import Shops from './pages/Shops.jsx'

// HashRouter: works as static files on S3/CloudFront with no server rewrites.
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <HashRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="new-customer" element={<NewCustomer />} />
          <Route path="replay" element={<Replay />} />
          <Route path="beat-the-model" element={<BeatModel />} />
          <Route path="score" element={<Score />} />
          <Route path="shops" element={<Shops />} />
        </Route>
      </Routes>
    </HashRouter>
  </StrictMode>,
)
