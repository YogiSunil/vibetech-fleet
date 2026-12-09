type Attempt = { identity: string; body: string; busy: boolean; uncertain: boolean }
export const paymentAttempts = new Map<string, Attempt>()
export const expenseAttempts = new Map<string, Attempt>()

window.addEventListener('fleet:auth-generation', () => {
  paymentAttempts.clear()
  expenseAttempts.clear()
})

export async function withFinancialLock<T>(key: string, operation: () => Promise<T>): Promise<T | undefined> {
  if (navigator.locks) return navigator.locks.request(key, { ifAvailable: true }, lock => lock ? operation() : undefined)
  return operation()
}
