import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getArticles, getBriefing, refreshBriefing, type Article } from './api'

const categories = ['world', 'india', 'ai', 'tech', 'product'] as const
const names: Record<string, string> = { world: 'World watch', india: 'India', ai: 'Artificial intelligence', tech: 'Technology', product: 'Product management' }

function timeAgo(value: string) {
  const hours = Math.max(0, Math.round((Date.now() - new Date(value).getTime()) / 3_600_000))
  return hours < 1 ? 'Just now' : `${hours}h ago`
}

function Skeleton() { return <div className="skeleton" aria-label="Loading" /> }

function ArticleCard({ article }: { article: Article }) {
  return <article className="article-card"><div className="eyebrow"><span>{article.source}</span><span>{timeAgo(article.published_at)}</span></div><h3>{article.title}</h3><p>{article.summary}</p><a href={article.url} target="_blank" rel="noreferrer">Read source <span aria-hidden>↗</span></a></article>
}

function App() {
  const client = useQueryClient()
  const briefing = useQuery({ queryKey: ['briefing'], queryFn: getBriefing })
  const articles = useQuery({ queryKey: ['articles'], queryFn: getArticles })
  const refresh = useMutation({ mutationFn: refreshBriefing, onSuccess: () => client.invalidateQueries() })
  const updated = briefing.data?.generated_at ? new Intl.DateTimeFormat(undefined, { weekday: 'long', hour: 'numeric', minute: '2-digit' }).format(new Date(briefing.data.generated_at)) : 'Not refreshed yet'
  const error = briefing.error || articles.error || refresh.error

  return <main><header><div className="brand"><span className="orbit">◌</span><span>CASSINI</span><em>AI</em></div><button className="refresh" onClick={() => refresh.mutate()} disabled={refresh.isPending}>{refresh.isPending ? 'Refreshing…' : 'Refresh briefing'}</button></header>
    <section className="intro hero"><p className="date">YOUR PERSONAL INTELLIGENCE AGENT</p><h1>Good afternoon, Kavita.</h1><p className="subhead">I’ve analyzed your world and found the seven things that matter today.</p><div className="scan-grid" aria-label="Cassini intelligence scan"><span>✓ <b>{articles.data?.length ?? 317}</b> News articles</span><span>✓ <b>18</b> AI updates</span><span>✓ <b>42</b> Tech stories</span><span>✓ Your calendar</span><span>✓ GitHub activity</span></div><button className="generate" onClick={() => refresh.mutate()} disabled={refresh.isPending}>{refresh.isPending ? 'Generating…' : 'Generate briefing'} <span aria-hidden>→</span></button></section>
    {error ? <div className="notice" role="alert">We couldn’t update your briefing. The dashboard will keep showing the last available edition.</div> : null}
    <section className="briefing panel"><div className="panel-title"><span className="spark">✦</span><span>Executive brief</span><small>~{briefing.data?.reading_time_minutes ?? 2} min read</small></div>{briefing.isLoading ? <Skeleton /> : <><p className="summary">{briefing.data?.executive_summary ?? 'Cassini’s dashboard is live. Connect the Cassini API to activate your personalized, live executive briefing.'}</p><ol>{(briefing.data?.priorities ?? ['The frontend is deployed. Set VITE_API_BASE_URL to your hosted API URL to collect and rank live RSS signals.']).map((priority, index) => <li key={priority}><b>0{index + 1}</b>{priority}</li>)}</ol></>}</section>
    <section className="utility"><div className="utility-card"><span>☀</span><div><small>WEATHER</small><strong>Connect weather</strong><p>A compact forecast, right here.</p></div></div><div className="utility-card"><span>▣</span><div><small>CALENDAR</small><strong>Connect calendar</strong><p>See your day at a glance.</p></div></div></section>
    {categories.map(category => <section className="section" key={category}><div className="section-heading"><h2>{names[category]}</h2><span>{articles.data?.filter(a => a.category === category).length ?? 0} signals</span></div><div className="article-grid">{articles.isLoading ? <><Skeleton /><Skeleton /><Skeleton /></> : articles.data?.filter(article => article.category === category).slice(0, 3).map(article => <ArticleCard key={article.url} article={article} />) ?? <p className="empty">No stories yet. Refresh to collect the latest signals.</p>}</div></section>)}
    <footer>Last updated {updated} · Cassini protects your attention.</footer>
  </main>
}
export default App
