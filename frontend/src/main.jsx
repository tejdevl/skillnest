import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router'
import { SiteLayout } from './layouts/SiteLayout'
import { HomePage } from './pages/HomePage'
import { AccountPage } from './pages/AccountPage'
import { DashboardPage } from './pages/DashboardPage'
import { CompanyDirectoryPage, CompanyProfilePage, MyCompaniesPage } from './pages/CompanyPages'
import { CompanyEditorPage } from './pages/CompanyEditorPage'
import { ApplyPage, ApplicantsPage, MyApplicationsPage } from './pages/ApplicationPages'
import { JobEditorPage } from './pages/JobEditorPage'
import { JobDetailPage, JobsPage, SavedJobsPage } from './pages/JobPages'
import { RecruiterJobsPage } from './pages/RecruiterJobsPage'
import { ProjectDetailPage, ProjectsPage, SavedProjectsPage } from './pages/ProjectPages'
import { ManageProjectsPage, ProjectEditorPage } from './pages/ManageProjectsPage'
import { MyProposalsPage, ProposePage, ReviewProposalsPage } from './pages/ProposalPages'
import { ContractDetailPage, ContractsPage } from './pages/ContractPages'
import { EditProfilePage, ProfilePage } from './pages/ProfilePage'
import { RecommendationsPage } from './pages/RecommendationsPage'
import { MessagesPage } from './pages/MessagesPage'
import { NotificationsPage } from './pages/NotificationsPage'
import { MyReportsPage, PublicReviewsPage } from './pages/ReviewPages'
import { LoadingState } from './components/PageStatus'
import { ProtectedRoute } from './components/ProtectedRoute'
import { AuthProvider } from './context/AuthContext'
import { CommunicationProvider } from './context/CommunicationContext'
import { NotFoundPage } from './pages/NotFoundPage'
import './styles.css'
import './product.css'
import './admin.css'

const StaffPage = lazy(() => import('./pages/StaffPage').then(module => ({ default: module.StaffPage })))
const AdminPage = lazy(() => import('./pages/AdminPage').then((module) => ({ default: module.AdminPage })))

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route element={<CommunicationProvider><SiteLayout /></CommunicationProvider>}>
            <Route index element={<HomePage />} />
            <Route path="jobs" element={<JobsPage />} />
            <Route path="jobs/:id" element={<JobDetailPage />} />
            <Route path="projects" element={<ProjectsPage />} />
            <Route path="projects/:id" element={<ProjectDetailPage />} />
            <Route path="companies" element={<CompanyDirectoryPage />} />
            <Route path="companies/:slug" element={<CompanyProfilePage />} />
            <Route path="people/:id/reviews" element={<PublicReviewsPage />} />
            <Route path="login" element={<AccountPage key="login" />} />
            <Route path="register" element={<AccountPage key="register" register />} />
            <Route element={<ProtectedRoute />}>
              <Route path="messages/:id?" element={<MessagesPage />} />
              <Route path="notifications" element={<NotificationsPage />} />
              <Route path="reports" element={<MyReportsPage />} />
              <Route path="dashboard" element={<DashboardPage />} />
              <Route path="profile" element={<ProfilePage />} />
              <Route path="profile/edit" element={<EditProfilePage />} />
              <Route path="dashboard/projects" element={<ManageProjectsPage />} />
              <Route path="dashboard/projects/new" element={<ProjectEditorPage />} />
              <Route path="dashboard/projects/:id/edit" element={<ProjectEditorPage />} />
              <Route path="dashboard/projects/:id/proposals" element={<ReviewProposalsPage />} />
              <Route path="dashboard/saved-projects" element={<SavedProjectsPage />} />
              <Route path="dashboard/contracts" element={<ContractsPage />} />
              <Route path="dashboard/contracts/:id" element={<ContractDetailPage />} />
              <Route element={<ProtectedRoute staff />}>
                <Route path="staff" element={<Suspense fallback={<LoadingState subject="staff workspace" />}><StaffPage /></Suspense>} />
              </Route>
              <Route element={<ProtectedRoute owner />}>
                <Route path="admin/:section?" element={<Suspense fallback={<div className="shell interior">
                  <LoadingState subject="platform administration" />
                </div>}><AdminPage /></Suspense>} />
              </Route>
              <Route element={<ProtectedRoute role="RECRUITER" />}>
                <Route path="dashboard/companies" element={<MyCompaniesPage />} />
                <Route path="dashboard/companies/new" element={<CompanyEditorPage key="new" />} />
                <Route path="dashboard/companies/:slug/edit" element={<CompanyEditorPage key="edit" />} />
                <Route path="dashboard/jobs" element={<RecruiterJobsPage />} />
                <Route path="dashboard/jobs/new" element={<JobEditorPage />} />
                <Route path="dashboard/jobs/:id/edit" element={<JobEditorPage />} />
                <Route path="dashboard/jobs/:id/applicants" element={<ApplicantsPage />} />
              </Route>
              <Route element={<ProtectedRoute role="MEMBER" />}>
                <Route path="dashboard/recommended-jobs" element={<RecommendationsPage kind="jobs" />} />
                <Route path="dashboard/recommended-projects" element={<RecommendationsPage kind="projects" />} />
                <Route path="jobs/:id/apply" element={<ApplyPage />} />
                <Route path="dashboard/applications" element={<MyApplicationsPage />} />
                <Route path="dashboard/saved-jobs" element={<SavedJobsPage />} />
                <Route path="projects/:id/propose" element={<ProposePage />} />
                <Route path="dashboard/proposals" element={<MyProposalsPage />} />
              </Route>
            </Route>
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
)
