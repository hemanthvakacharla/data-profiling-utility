import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './state/auth'
import { AppShell } from './components/AppShell'
import { Spinner } from './components/ui'
import SignIn from './pages/SignIn'
import Home from './pages/Home'
import Connect from './pages/Connect'
import Databases from './pages/Databases'
import Objects from './pages/Objects'
import Configure from './pages/Configure'
import RunProgress from './pages/RunProgress'
import Results from './pages/Results'
import Runs from './pages/Runs'
import LamLog from './pages/LamLog'
import Help from './pages/Help'

function Protected({ children }: { children: React.ReactNode }) {
  const { status, loading } = useAuth()
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner label="Checking your session" />
      </div>
    )
  }
  if (!status?.authenticated) return <Navigate to="/signin" replace />
  return <AppShell>{children}</AppShell>
}

export default function App() {
  return (
    <Routes>
      <Route path="/signin" element={<SignIn />} />
      <Route path="/" element={<Protected><Home /></Protected>} />
      <Route path="/connect" element={<Protected><Connect /></Protected>} />
      <Route path="/databases" element={<Protected><Databases /></Protected>} />
      <Route path="/objects" element={<Protected><Objects /></Protected>} />
      <Route path="/profile/configure" element={<Protected><Configure /></Protected>} />
      <Route path="/profile/run/:runId" element={<Protected><RunProgress /></Protected>} />
      <Route path="/profile/results/:runId" element={<Protected><Results /></Protected>} />
      <Route path="/runs" element={<Protected><Runs /></Protected>} />
      <Route path="/lamlog" element={<Protected><LamLog /></Protected>} />
      <Route path="/help" element={<Protected><Help /></Protected>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
