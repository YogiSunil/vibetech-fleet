import { useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Navigate } from 'react-router-dom'
import { z } from 'zod'
import { ArrowRight, Eye, EyeOff, ShieldCheck, Truck } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ApiError } from '@/lib/api'
import { useAuth } from './auth'

const schema = z.object({
  email: z.email('Enter a valid email address.'),
  password: z.string().min(1, 'Enter your password.').max(128, 'Password is too long.'),
})
type FormValues = z.infer<typeof schema>

export function Login() {
  const auth = useAuth()
  const [visible, setVisible] = useState(false)
  const [error, setError] = useState('')
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<FormValues>({ resolver: zodResolver(schema) })
  if (auth.state === 'authenticated') return <Navigate to="/dashboard" replace />
  if (auth.state === 'loading') return <div className="screen-center">Checking your session...</div>
  if (auth.state === 'error') return <div className="screen-center"><div><p>Unable to check your session.</p><Button onClick={auth.retry}>Try again</Button></div></div>
  const submit = async ({ email, password }: FormValues) => {
    setError('')
    try { await auth.login(email, password) }
    catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? 'Invalid email or password.' : err instanceof ApiError ? err.message : 'Unable to sign in. Please try again.')
    }
  }
  return <main className="login-page">
    <section className="login-brand-panel">
      <a className="brand brand-light" href="/login"><span className="brand-mark">V</span><span>VibeTech <strong>Fleet</strong></span></a>
      <div className="login-brand-copy"><span className="eyebrow eyebrow-light"><span className="pulse-dot" /> FLEET OPERATIONS, SIMPLIFIED</span>
        <h1>Keep your fleet<br />moving forward.</h1>
        <p>One clear view of your operations, from the first mile to the final delivery.</p>
        <div className="login-feature"><span className="login-feature-icon"><Truck size={20} /></span><span><strong>Built for the road ahead</strong><small>Make informed decisions with your real fleet data.</small></span></div>
      </div>
      <p className="login-footnote">A clearer way to run your fleet.</p>
    </section>
    <section className="login-form-panel">
      <div className="login-form-wrap">
        <div className="mobile-brand brand"><span className="brand-mark">V</span><span>VibeTech <strong>Fleet</strong></span></div>
        <span className="eyebrow">WELCOME BACK</span><h2>Sign in to your account</h2>
        <p className="muted login-intro">Your fleet, finances, and operations in one place.</p>
        <form onSubmit={handleSubmit(submit)} noValidate>
          <label htmlFor="email">Email address</label>
          <input id="email" type="email" autoComplete="username" placeholder="you@company.com" aria-invalid={!!errors.email} {...register('email')} />
          {errors.email && <p className="field-error" role="alert">{errors.email.message}</p>}
          <label htmlFor="password">Password</label>
          <div className="password-wrap"><input id="password" type={visible ? 'text' : 'password'} autoComplete="current-password" placeholder="Enter your password" aria-invalid={!!errors.password} {...register('password')} />
            <button type="button" className="password-toggle" aria-label={visible ? 'Hide password' : 'Show password'} onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
          {errors.password && <p className="field-error" role="alert">{errors.password.message}</p>}
          {error && <div className="error-banner" role="alert">{error}</div>}
          <Button type="submit" className="login-submit" disabled={isSubmitting}>{isSubmitting ? 'Signing in...' : 'Sign in'} <ArrowRight size={16} /></Button>
        </form>
        <div className="login-security"><ShieldCheck size={16} /> Secure access for your organization</div>
      </div>
    </section>
  </main>
}
