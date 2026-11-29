import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { useAuthStore } from "@/features/auth/useAuthStore"
import { LoginPage } from "@/features/auth/LoginPage"
import { Layout } from "@/shared/Layout"
import type { ReactElement } from "react"
import { moduleRoutes } from "@/modules/index.generated"

interface ModuleRoute { path: string; element: ReactElement }
const appModuleRoutes = moduleRoutes as ModuleRoute[]

import { NotFoundPage } from "@/shared/NotFoundPage"
import { LandingRedirect } from "@/features/profile/LandingRedirect"
import { lazyPage } from "@/shared/lazyPage"
// Seiten werden erst beim Aufruf geladen (Review 29.11.2026, Etappe B). Direkt
// importiert bleiben nur Login, Layout, Guards und die Landing-Weiche. Die
// Suspense-Grenze sitzt in AccessOutlet, damit das Layout stehen bleibt.
const DashboardPage = lazyPage(() => import("@/features/dashboard/DashboardPage"), "DashboardPage")
const OfficePage = lazyPage(() => import("@/features/office/OfficePage"), "OfficePage")
const SessionDetailPage = lazyPage(() => import("@/features/analytics/SessionDetailPage"), "SessionDetailPage")
const ChatPage = lazyPage(() => import("@/features/chat/ChatPage"), "ChatPage")
const LlmPage = lazyPage(() => import("@/features/llm/LlmPage"), "LlmPage")
const CatalogPage = lazyPage(() => import("@/features/llm/CatalogPage"), "CatalogPage")
const McpPage = lazyPage(() => import("@/features/mcp/McpPage"), "McpPage")
const SkillsPage = lazyPage(() => import("@/features/skills/SkillsPage"), "SkillsPage")
const CredentialsPage = lazyPage(() => import("@/features/credentials/CredentialsPage"), "CredentialsPage")
const SystemPage = lazyPage(() => import("@/features/system/SystemPage"), "SystemPage")
const SettingsPage = lazyPage(() => import("@/features/system/SettingsPage"), "SettingsPage")
const SettingsHubPage = lazyPage(() => import("@/features/settings/SettingsHubPage"), "SettingsHubPage")
const UsersPage = lazyPage(() => import("@/features/users/UsersPage"), "UsersPage")
const ProfilePage = lazyPage(() => import("@/features/profile/ProfilePage"), "ProfilePage")
const UiKitPage = lazyPage(() => import("@/features/uikit/UiKitPage"), "UiKitPage")
const PluginsPage = lazyPage(() => import("@/features/plugins/PluginsPage"), "PluginsPage")
const ExtensionsPage = lazyPage(() => import("@/features/extensions/ExtensionsPage"), "ExtensionsPage")
const ModulesPage = lazyPage(() => import("@/features/modules/ModulesPage"), "ModulesPage")
const CommunicationPage = lazyPage(() => import("@/features/communication/CommunicationPage"), "CommunicationPage")
const TeamchatPage = lazyPage(() => import("@/features/teamchat/TeamchatPage"), "TeamchatPage")
const VMsPage = lazyPage(() => import("@/features/vms/VMsPage"), "VMsPage")
const ContainersPage = lazyPage(() => import("@/features/containers/ContainersPage"), "ContainersPage")
const ContainerDetailPage = lazyPage(() => import("@/features/containers/ContainerDetailPage"), "ContainerDetailPage")
const ButlerPage = lazyPage(() => import("@/features/butler/ButlerPage"), "ButlerPage")
const BuddyPage = lazyPage(() => import("@/features/buddy/BuddyPage"), "BuddyPage")
const BuddySettingsPage = lazyPage(() => import("@/features/buddy/BuddySettingsPage"), "BuddySettingsPage")
const DataminingPage = lazyPage(() => import("@/features/datamining/DataminingPage"), "DataminingPage")
const MemoryPage = lazyPage(() => import("@/features/memory/MemoryPage"), "MemoryPage")
const HelpPage = lazyPage(() => import("@/features/help/HelpPage"), "HelpPage")
const ZahnfeePage = lazyPage(() => import("@/features/zahnfee/ZahnfeePage"), "ZahnfeePage")
const FederationPage = lazyPage(() => import("@/features/federation/FederationPage"), "FederationPage")
const StreamingPage = lazyPage(() => import("@/features/streaming/StreamingPage"), "StreamingPage")
const ProjectCockpitPage = lazyPage(() => import("@/features/cockpit/ProjectCockpitPage"), "ProjectCockpitPage")
const MediaCockpitPage = lazyPage(() => import("@/features/cockpit/MediaCockpitPage"), "MediaCockpitPage")
const VaultCockpitPage = lazyPage(() => import("@/features/cockpit/VaultCockpitPage"), "VaultCockpitPage")
const AdminCockpitPage = lazyPage(() => import("@/features/cockpit/AdminCockpitPage"), "AdminCockpitPage")
const WerkstattCockpitPage = lazyPage(() => import("@/features/cockpit/WerkstattCockpitPage"), "WerkstattCockpitPage")
const StartDeskPage = lazyPage(() => import("@/features/startdesk/StartDeskPage"), "StartDeskPage")

function Guard({ children }: { children: React.ReactNode }) {
  const token = useAuthStore((s) => s.token)
  if (!token) return <Navigate to="/login" replace />
  return <>{children}</>
}

function AdminGuard({ children }: { children: React.ReactNode }) {
  const role = useAuthStore((s) => s.role)
  if (role !== "admin") return <Navigate to="/" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <Guard>
              <Layout />
            </Guard>
          }
        >
          <Route index element={<LandingRedirect />} />
          <Route path="start" element={<StartDeskPage />} />
          <Route path="buddy" element={<BuddyPage />} />
          <Route path="buddy/settings" element={<BuddySettingsPage />} />
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="office" element={<OfficePage />} />
          <Route path="analytics/session/:sid" element={<SessionDetailPage />} />
          <Route path="werkstatt" element={<WerkstattCockpitPage />} />
          <Route path="werkstatt/:sid" element={<ChatPage />} />
          <Route path="devchat" element={<Navigate to="/werkstatt" replace />} />
          {/* Agenten bleiben vorerst im Settings-Hub; Projekte bekommen ein neues Cockpit. */}
          <Route path="agents" element={<Navigate to="/settings/agents" replace />} />
          <Route path="projects" element={<ProjectCockpitPage />} />
          <Route path="media" element={<MediaCockpitPage />} />
          <Route path="vault" element={<VaultCockpitPage />} />
          <Route path="admin" element={<AdminGuard><AdminCockpitPage /></AdminGuard>} />
          <Route path="communication" element={<CommunicationPage />} />
          <Route path="teamchat" element={<TeamchatPage />} />
          <Route path="vms" element={<VMsPage />} />
          <Route path="containers" element={<ContainersPage />} />
          <Route path="containers/:id" element={<ContainerDetailPage />} />
          <Route path="butler" element={<ButlerPage />} />
          <Route path="federation" element={<FederationPage />} />
          <Route path="streaming" element={<StreamingPage />} />
          <Route path="datamining" element={<DataminingPage />} />
          <Route path="memory" element={<MemoryPage />} />
          <Route path="llm" element={<LlmPage />} />
          <Route path="llm/catalog" element={<CatalogPage />} />
          <Route path="mcp" element={<McpPage />} />
          <Route path="skills" element={<SkillsPage />} />
          <Route path="ui-kit" element={<UiKitPage />} />
          <Route path="credentials" element={<CredentialsPage />} />
          <Route path="settings" element={<SettingsHubPage />} />
          <Route path="settings/:groupId" element={<SettingsHubPage />} />
          <Route path="system" element={<SystemPage />} />
          <Route path="system/settings" element={<AdminGuard><SettingsPage /></AdminGuard>} />
          <Route path="users" element={<AdminGuard><UsersPage /></AdminGuard>} />
          <Route path="plugins" element={<AdminGuard><PluginsPage /></AdminGuard>} />
          <Route path="extensions" element={<AdminGuard><ExtensionsPage /></AdminGuard>} />
          <Route path="modules" element={<AdminGuard><ModulesPage /></AdminGuard>} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="help" element={<HelpPage />} />
          <Route path="zahnfee" element={<AdminGuard><ZahnfeePage /></AdminGuard>} />
          {appModuleRoutes.map((r) => (
            <Route key={r.path} path={r.path} element={r.element} />
          ))}
          <Route path="*" element={<NotFoundPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
