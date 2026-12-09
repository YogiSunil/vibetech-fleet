import type { QueryClient } from '@tanstack/react-query'

export async function refreshFleet(client: QueryClient, identity: string) {
  await Promise.all(['fleet', 'truck', 'truck-profile', 'truck-list', 'summary', 'performance', 'activity', 'receivables'].map(
    key => client.invalidateQueries({ queryKey: [key, identity] }),
  ))
}
