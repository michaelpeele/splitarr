const API_BASE = '/api/v1'

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const err = await res.text()
    throw new Error(err || `API error: ${res.status}`)
  }
  return res.json()
}

export const api = {
  // Queue
  getQueue: (status?: string) => {
    const qs = status ? `?status=${status}` : ''
    return request<any[]>(`/queue${qs}`)
  },
  getJob: (id: number) => request<any>(`/queue/${id}`),
  approveJob: (id: number, selectedTime?: number) =>
    request<any>(`/queue/${id}/approve`, {
      method: 'POST',
      body: JSON.stringify({ selected_time: selectedTime }),
    }),
  rejectJob: (id: number) =>
    request<any>(`/queue/${id}/reject`, { method: 'POST' }),
  manualSplit: (id: number, time: number) =>
    request<any>(`/queue/${id}/manual`, {
      method: 'POST',
      body: JSON.stringify({ selected_time: time }),
    }),
  cancelJob: (id: number) =>
    request<any>(`/queue/${id}/cancel`, { method: 'POST' }),
  startScan: () => request<any>(`/queue/scan`, { method: 'POST' }),
  getScan: (id: number) => request<any>(`/queue/scans/${id}`),
  getJobFrames: (id: number) =>
    request<{ timestamp: number; url: string }[]>(`/queue/${id}/frames`),

  // Settings
  getSettings: () => request<Record<string, any>>('/settings'),
  updateSetting: (key: string, value: any) =>
    request(`/settings/${key}`, {
      method: 'PUT',
      body: JSON.stringify(value),
    }),

  // Folders
  getFolders: () => request<any[]>('/folders'),
  addFolder: (folder: { path: string; recursive?: boolean; enabled?: boolean }) =>
    request<any>('/folders', {
      method: 'POST',
      body: JSON.stringify(folder),
    }),
  deleteFolder: (id: number) =>
    request<any>(`/folders/${id}`, { method: 'DELETE' }),
}
