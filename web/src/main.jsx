import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter, Routes, Route } from 'react-router-dom'
import './index.css'
import Layout from './components/Layout.jsx'
import Dashboard from './pages/Dashboard.jsx'
import NewCustomer from './pages/NewCustomer.jsx'
import Replay from './pages/Replay.jsx'
import BeatModel from './pages/BeatModel.jsx'
import Proof from './pages/Proof.jsx'
import Score from './pages/Score.jsx'
import Built from './pages/Built.jsx'
import Report from './pages/Report.jsx'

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
          <Route path="proof" element={<Proof />} />
          <Route path="score" element={<Score />} />
          <Route path="built" element={<Built />} />
          <Route path="report" element={<Report />} />
        </Route>
      </Routes>
    </HashRouter>
  </StrictMode>,
)
