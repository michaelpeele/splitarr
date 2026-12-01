import { HashRouter, Route, Routes } from 'react-router-dom';
import Layout from './components/organisms/Layout';
import { LibraryProvider } from './context/LibraryContext';
import Activity from './pages/Activity';
import Dashboard from './pages/Dashboard';
import EpisodeReview from './pages/EpisodeReview';
import Library from './pages/Library';
import Log from './pages/Log';
import Queue from './pages/Queue';
import Settings from './pages/Settings';
import ShowDetail from './pages/ShowDetail';
import Updates from './pages/Updates';

export default function App() {
  return (
    <LibraryProvider>
      {/* Hash routing keeps the current page across a refresh without a
          server-side SPA rewrite (`/#queue`), matching Curatarr. */}
      <HashRouter>
        <Layout>
          <Routes>
            <Route path="/" element={<Library />} />
            <Route path="/shows/:showId" element={<ShowDetail />} />
            <Route path="/episodes/:episodeId/review" element={<EpisodeReview />} />
            <Route path="/queue" element={<Queue />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/updates" element={<Updates />} />
            <Route path="/activity" element={<Activity />} />
            <Route path="/log" element={<Log />} />
            <Route path="/dashboard" element={<Dashboard />} />
          </Routes>
        </Layout>
      </HashRouter>
    </LibraryProvider>
  );
}
