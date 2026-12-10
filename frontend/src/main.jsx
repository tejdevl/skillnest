import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router'
import { SiteLayout } from './layouts/SiteLayout'
import { HomePage } from './pages/HomePage'
import { OpportunitiesPage } from './pages/OpportunitiesPage'
import { AccountPage } from './pages/AccountPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { jobs, projects } from './utils/opportunities'
import './styles.css'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<SiteLayout />}>
          <Route index element={<HomePage />} />
          <Route path="jobs" element={<OpportunitiesPage title="Sample jobs" items={jobs} />} />
          <Route path="projects" element={<OpportunitiesPage title="Sample freelance projects" items={projects} />} />
          <Route path="login" element={<AccountPage />} />
          <Route path="register" element={<AccountPage register />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
