import axios from 'axios'
export type Article = { id?: number; title: string; source: string; url: string; category: string; summary: string; published_at: string; importance: number }
export type Briefing = { greeting: string; executive_summary: string; priorities: string[]; generated_at: string; reading_time_minutes: number; article_count: number }
export type ChatSource = { title: string; source: string; url: string }
export type ChatResponse = { answer: string; sources: ChatSource[] }
// Local development uses Vite's same-origin proxy. Set VITE_API_BASE_URL for a deployed API.
const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL ?? '' })
export const getArticles = () => api.get<Article[]>('/api/articles').then(r => r.data)
export const getBriefing = () => api.get<Briefing>('/api/briefing').then(r => r.data)
export const refreshBriefing = () => api.post<{ briefing: Briefing; articles_collected: number }>('/api/briefing/refresh').then(r => r.data)
export const askCassini = (message: string) => api.post<ChatResponse>('/api/chat', { message, conversation_history: [] }).then(r => r.data)
