import React, { useCallback, useEffect, useState } from 'react'

const PAGES = [
  '教索屏', '录点链', '回放轨', '书签位', '书签占用簿', '书签拒行', '世代表',
  '急停栓', '围栏区', '关节态', '传感册', '教索核',
]
const LIST_MAP = {
  录点链: '录点链',
  回放轨: '回放轨',
  书签位: '书签位',
  书签占用簿: '书签占用簿',
  书签拒行: '书签拒行',
  急停栓: '急停栓',
  围栏区: '围栏区',
  关节态: '关节态',
  传感册: '传感册',
  教索核: null,
  教索屏: null,
  世代表: null,
}

async function api(path, opts) {
  const r = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

function 回执文案(path, r) {
  if (!r || typeof r !== 'object') return String(r)
  if (r.ok === false) return `未成：${r.错码 || '未知原因'}`
  if (path.includes('清场归零')) return `已清场。急停${r.急停 || '松'}，围栏 ${r.围栏 ?? '—'} 区开着。`
  if (path.includes('灌一撮录点')) {
    const rows = r.行 || []
    const list = rows.map((x) => `${x.点号}（序 ${x.序}）`).join('、')
    return `已灌录点 ${rows.length} 条${list ? '：' + list : '。'}`
  }
  if (path.includes('开回放')) return `已开回放。轨号 ${r.轨号 || '—'}，进度序 ${r.进度序 ?? '—'}。`
  if (path.includes('停书签位')) {
    return `回放停在书签位。轨号 ${r.轨号}，书签号 ${r.书签号}，书签世代 ${r.书签世代}，证号 ${r.证号}。`
  }
  if (path.includes('清签')) return `已清签，释放轨：${(r.释放 || []).join('、') || '无'}。`
  if (path.includes('撕签')) return `已撕签（轨号 ${r.轨号}），占用仍闭置，再开回放须红。`
  if (path.includes('书签证半写')) return `已注入半写书签证（轨号 ${r.轨号}）：证号缺省，双开须闭置。`
  if (path.includes('书签对账')) return `对账完成，闭置补占轨：${(r.闭置补占 || []).join('、') || '无'}。`
  if (path.includes('扳急停')) return `急停已扳。打断回放轨 ${r.打断轨 ?? 0} 条。`
  if (path.includes('松急停')) return `急停已松。`
  if (path.includes('半截录点')) return r.半截脏 ? '已打半截录点脏标，教索核会未齐。' : '半截录点已执行。'
  return '操作完成。'
}

function 态签(态) {
  const cls = 态 === '占' ? 'tag 占' : 态 === '撕' ? 'tag 撕' : 态 === '撤' ? 'tag 撤' : 'tag'
  return <span className={cls}>{String(态)}</span>
}

export default function App() {
  const [page, setPage] = useState('教索屏')
  const [概, set概] = useState(null)
  const [rows, setRows] = useState([])
  const [核, set核] = useState(null)
  const [徽, set徽] = useState(null)
  const [代表, set代表] = useState(null)
  const [查轨, set查轨] = useState('')
  const [样张, set样张] = useState(null)
  const [证, set证] = useState(null)
  const [msg, setMsg] = useState('')

  const refresh = useCallback(async () => {
    const g = await api('/api/情概况')
    set概(g)
    if (page === '教索核') {
      set核(await api('/api/教索核'))
      setRows([])
    } else if (page === '世代表') {
      set代表(await api('/api/世代表'))
      setRows([])
    } else if (LIST_MAP[page]) {
      setRows(await api('/api/列表/' + LIST_MAP[page]))
      set核(null)
    } else {
      setRows([])
      set核(null)
    }
    if (page === '回放轨' || page === '教索屏') {
      set徽(await api('/api/书签徽'))
    }
  }, [page])

  useEffect(() => { refresh().catch((e) => setMsg(String(e))) }, [refresh])

  async function act(path, body) {
    setMsg('')
    try {
      const r = await api(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined })
      setMsg(回执文案(path, r))
      await refresh()
    } catch (e) {
      setMsg(`失败：${e.message || String(e)}`)
    }
  }

  async function 查双开() {
    if (!查轨.trim()) return
    setMsg('')
    try {
      const r = await api('/api/双开样张/' + encodeURIComponent(查轨.trim()))
      set样张(r)
    } catch (e) {
      setMsg(`失败：${e.message || String(e)}`)
    }
  }

  async function 查证() {
    if (!查轨.trim()) return
    setMsg('')
    try {
      set证(await api('/api/读书签证/' + encodeURIComponent(查轨.trim())))
    } catch (e) {
      setMsg(`失败：${e.message || String(e)}`)
    }
  }

  const cols = rows[0] ? Object.keys(rows[0]) : []
  const 闸门键 = (
    <div className="actions">
      <button onClick={() => act('/api/开回放')}>开回放</button>
      <button className="accent" onClick={() => act('/api/停书签位')}>停书签位</button>
      <button className="go" onClick={() => act('/api/清签')}>清签（全清）</button>
      <button className="fault" onClick={() => act('/api/撕签', { 轨号: 查轨 })} disabled={!查轨}>
        撕签（按轨）
      </button>
      <button className="fault" onClick={() => act('/api/书签证半写', { 轨号: 查轨 })} disabled={!查轨}>
        半写注入（按轨）
      </button>
      <button onClick={() => act('/api/书签对账')}>书签对账</button>
    </div>
  )

  return (
    <div className="shell">
      <header className="hero">
        <div>
          <p className="eyebrow">机器人示教控制</p>
          <h1>教索</h1>
          <p className="lede">录点成链，回放受急停与围栏约束；书签占用未清，禁二次开回放。</p>
        </div>
        <div className="stats">
          <div><b>{概?.录点活 ?? '—'}</b><span>录点活</span></div>
          <div><b>{概?.回放中 ?? '—'}</b><span>回放中</span></div>
          <div className={概?.急停态 === '扳' ? 'danger' : ''}><b>{概?.急停态 ?? '—'}</b><span>急停</span></div>
          <div className={概?.书签占用 ? 'danger' : ''}><b>{概?.书签占用 ?? '—'}</b><span>书签占用</span></div>
        </div>
      </header>

      <main className="panel">
        {page === '教索屏' && (
          <section>
            <h2>教索屏 · 书签禁重入</h2>
            <div className="actions">
              <button onClick={() => act('/api/清场归零')}>清场归零</button>
              <button onClick={() => act('/api/灌一撮录点', { 条数: 3 })}>灌一撮录点</button>
              <button className="warn" onClick={() => act('/api/扳急停')}>扳急停</button>
              <button onClick={() => act('/api/松急停')}>松急停</button>
              <button onClick={() => act('/api/半截录点')}>半截录点</button>
            </div>
            {闸门键}
            <p className="hint">
              先清场灌点，开回放后停书签位即持书签证；占用未清再开回放看红（错码前缀「书签」），
              清签是唯一合法释放，清后正例须绿。
            </p>
            {徽 && <书签徽表 徽={徽} />}
          </section>
        )}

        {page === '回放轨' && (
          <section>
            <h2>回放轨 · 书签徽</h2>
            {闸门键}
            <div className="查行">
              <input
                value={查轨}
                onChange={(e) => set查轨(e.target.value)}
                placeholder="输入轨号，查书签证 / 双开样张"
              />
              <button onClick={查证}>读书签证</button>
              <button onClick={查双开}>查双开样张</button>
            </div>
            {证 && (
              <div className="msg">
                书签证：{证.有证 ? '有' : '无'}｜臂号 {证.臂号 ?? '—'}｜轨号 {证.轨号}
                ｜书签世代 {证.书签世代 ?? '—'}｜证号 {证.证号 ?? '—'}
                {证.态 ? `｜占用态 ${证.态}` : ''}
              </div>
            )}
            {样张 && (
              <div className="msg">
                双开样张（按轨号 {样张.轨号} 过滤）：
                {样张.样张.length === 0
                  ? ' 空，无双开。'
                  : ` 发现 ${样张.样张.length} 条重复轨，异常！`}
              </div>
            )}
            <table>
              <thead>
                <tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr>
              </thead>
              <tbody>
                {rows.map((row, i) => (
                  <tr key={i}>{cols.map((c) => <td key={c}>{String(row[c])}</td>)}</tr>
                ))}
              </tbody>
            </table>
            {徽 && <书签徽表 徽={徽} />}
          </section>
        )}

        {page === '世代表' && 代表 && (
          <section>
            <h2>书签世代表（导出）</h2>
            <p className="hint">列名固定「书签世代」，禁止与超时世代列同名。</p>
            <table>
              <thead>
                <tr>{Object.keys(代表.行[0] || { 轨号: 1, 臂号: 1, 书签号: 1, 书签世代: 1, 证号: 1, 态: 1, 时: 1 }).map((c) => <th key={c}>{c}</th>)}</tr>
              </thead>
              <tbody>
                {代表.行.map((r, i) => (
                  <tr key={i}>
                    <td>{r.轨号}</td><td>{r.臂号}</td><td>{r.书签号}</td>
                    <td>{r.书签世代 ?? '—'}</td><td>{r.证号 ?? '—'}</td>
                    <td>{态签(r.态)}</td><td>{r.时}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {page === '教索核' && 核 && (
          <section>
            <h2>教索核</h2>
            <p className={核.核对位 === '通过' ? 'ok' : 'bad'}>核对位：{核.核对位}</p>
            <table>
              <tbody>
                {Object.entries(核).filter(([k]) => k !== '书签核列').map(([k, v]) => (
                  <tr key={k}><th>{k}</th><td>{String(v)}</td></tr>
                ))}
              </tbody>
            </table>
            <h3>书签核列：臂号 · 书签证有无 · 轨态 · 书签世代</h3>
            <table>
              <thead>
                <tr><th>臂号</th><th>轨号</th><th>书签证有无</th><th>轨态</th><th>书签世代</th></tr>
              </thead>
              <tbody>
                {(核.书签核列 || []).map((r, i) => (
                  <tr key={i}>
                    <td>{r.臂号}</td>
                    <td>{r.轨号}</td>
                    <td>{r.书签证有无 ? '有' : '无'}</td>
                    <td>{r.轨态 ?? '—'}</td>
                    <td>{r.书签世代 ?? '—'}</td>
                  </tr>
                ))}
                {核.书签核列?.length === 0 && <tr><td colSpan={5}>无未释放占用</td></tr>}
              </tbody>
            </table>
          </section>
        )}

        {LIST_MAP[page] && page !== '回放轨' && (
          <section>
            <h2>{page}</h2>
            <div className="actions">
              {page === '录点链' && <button onClick={() => act('/api/灌一撮录点', { 条数: 3 })}>灌一撮录点</button>}
              {page === '急停栓' && (
                <>
                  <button className="warn" onClick={() => act('/api/扳急停')}>扳急停</button>
                  <button onClick={() => act('/api/松急停')}>松急停</button>
                </>
              )}
            </div>
            <table>
              <thead>
                <tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr>
              </thead>
              <tbody>
                {rows.map((row, i) => (
                  <tr key={i}>
                    {cols.map((c) => (
                      <td key={c}>{c === '态' && ['占', '撕', '撤'].includes(row[c]) ? 态签(row[c]) : String(row[c])}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {msg && <p className="msg">{msg}</p>}
      </main>

      <nav className="dock">
        {PAGES.map((p) => (
          <button key={p} className={page === p ? 'on' : ''} onClick={() => setPage(p)}>{p}</button>
        ))}
      </nav>
    </div>
  )
}

function 书签徽表({ 徽 }) {
  if (!徽?.行?.length) return <p className="hint">暂无书签占用。</p>
  return (
    <>
      <h3>书签徽（书签号与轨号同屏）</h3>
      <table>
        <thead>
          <tr><th>轨号</th><th>书签号</th><th>臂号</th><th>序</th><th>书签世代</th><th>证号</th><th>占用态</th></tr>
        </thead>
        <tbody>
          {徽.行.map((r, i) => (
            <tr key={i}>
              <td>{r.轨号}</td>
              <td>{r.书签号}</td>
              <td>{r.臂号}</td>
              <td>{r.序 ?? '—'}</td>
              <td>{r.书签世代 ?? '—'}</td>
              <td>{r.证号 ?? '—'}</td>
              <td>{态签(r.态)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
