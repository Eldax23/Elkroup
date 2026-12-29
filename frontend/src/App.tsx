import { Route, Routes } from 'react-router';
import { GuestsOnly, MembersOnly } from './components/access';
import { Layout } from './components/Layout';
import { ScrollToTop } from './components/ScrollToTop';
import { AuthProvider } from './lib/auth';
import { CheckEmailPage } from './pages/account/CheckEmailPage';
import { ForgotPasswordPage } from './pages/account/ForgotPasswordPage';
import { LoginPage } from './pages/account/LoginPage';
import { ResetPasswordPage } from './pages/account/ResetPasswordPage';
import { SignupPage } from './pages/account/SignupPage';
import { VerifyEmailPage } from './pages/account/VerifyEmailPage';
import { HomePage } from './pages/home/HomePage';
import { NotFoundPage } from './pages/NotFoundPage';

export function App() {
  return (
    <AuthProvider>
      <ScrollToTop />
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<HomePage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
        <Route element={<GuestsOnly to="/" />}>
          <Route path="login" element={<LoginPage />} />
        </Route>
        <Route element={<GuestsOnly to="/check-email" />}>
          <Route path="signup" element={<SignupPage />} />
        </Route>
        <Route path="forgot-password" element={<ForgotPasswordPage />} />
        {/* the links in the emails open these two */}
        <Route path="reset-password" element={<ResetPasswordPage />} />
        <Route path="verify-email" element={<VerifyEmailPage />} />
        <Route element={<MembersOnly />}>
          <Route path="check-email" element={<CheckEmailPage />} />
        </Route>
      </Routes>
    </AuthProvider>
  );
}
