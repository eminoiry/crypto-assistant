import { useCallback, useEffect, useRef, useState } from 'react'
import { get } from './api.js'

// Consulta periódica; pausa com a aba escondida. Mantém o último valor se uma consulta falhar.
export function useConsulta(url, ms = 3000) {
  const [dados, setDados] = useState(null)
  const [erro, setErro] = useState(false)
  const atualizar = useCallback(async () => {
    try { setDados(await get(url)); setErro(false) } catch { setErro(true) }
  }, [url])
  useEffect(() => {
    atualizar()
    const t = setInterval(() => { if (!document.hidden) atualizar() }, ms)
    return () => clearInterval(t)
  }, [atualizar, ms])
  return { dados, erro, atualizar }
}

export function useTema() {
  const [tema, setTema] = useState(() => localStorage.getItem('tema') || 'auto')
  useEffect(() => {
    if (tema === 'auto') document.documentElement.removeAttribute('data-tema')
    else document.documentElement.setAttribute('data-tema', tema)
    localStorage.setItem('tema', tema)
  }, [tema])
  return [tema, setTema]
}

// O estado da tela mora no endereço (#/rota?x=y): voltar, recarregar e favoritos funcionam.
export function useRota() {
  const ler = () => {
    const [caminho, consulta = ''] = (location.hash.slice(1) || '/inicio').split('?')
    return { caminho, params: Object.fromEntries(new URLSearchParams(consulta)) }
  }
  const [rota, setRota] = useState(ler)
  useEffect(() => { const f = () => setRota(ler()); addEventListener('hashchange', f); return () => removeEventListener('hashchange', f) }, [])
  const ir = (caminho, params = rota.params) => {
    const q = new URLSearchParams(params).toString()
    location.hash = q ? `${caminho}?${q}` : caminho
  }
  return [rota, ir]
}

export function useModo() {
  const [avancado, setAvancado] = useState(() => localStorage.getItem('modo') === 'avancado')
  useEffect(() => { localStorage.setItem('modo', avancado ? 'avancado' : 'basico') }, [avancado])
  return [avancado, setAvancado]
}

// <dialog> nativo: foco preso, Esc fecha, clique fora fecha.
export function Dialogo({ aberto, aoFechar, titulo, children }) {
  const ref = useRef(null)
  useEffect(() => {
    const d = ref.current
    if (aberto && !d.open) d.showModal()
    if (!aberto && d.open) d.close()
  }, [aberto])
  // Fechando, o conteúdo fica até a transição acabar: sai pelo mesmo caminho por onde entrou.
  const [montado, setMontado] = useState(false)
  const ultimo = useRef(null)
  useEffect(() => {
    if (aberto) return setMontado(true)
    const t = setTimeout(() => setMontado(false), 220)
    return () => clearTimeout(t)
  }, [aberto])
  if (aberto) ultimo.current = { titulo, children }
  const visto = aberto || montado ? ultimo.current : null
  const idTitulo = `t-${(visto?.titulo ?? titulo).replace(/\W+/g, '-')}`
  return (
    <dialog ref={ref} aria-labelledby={idTitulo} onClose={aoFechar} onClick={(e) => e.target === ref.current && aoFechar()}>
      {visto && (
        <div className="folha">
          <div className="folha-topo">
            <h2 id={idTitulo}>{visto.titulo}</h2>
            <button className="icone-btn" onClick={aoFechar} aria-label="Fechar"><Fechar /></button>
          </div>
          {visto.children}
        </div>
      )}
    </dialog>
  )
}

export function Chave({ rotulo, descricao, ligado, aoMudar }) {
  const id = `ch-${rotulo.replace(/\W+/g, '-')}`
  return (
    <div className="chave">
      <div>
        <div id={id} style={{ fontWeight: 600 }}>{rotulo}</div>
        {descricao && <div className="ajuda">{descricao}</div>}
      </div>
      <button role="switch" aria-checked={ligado} aria-labelledby={id} onClick={() => aoMudar(!ligado)} />
    </div>
  )
}

export const Fechar = () => (
  <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
)
export const Engrenagem = () => (
  <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
    <circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1" />
  </svg>
)
const Ico = ({ children }) => (
  <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{children}</svg>
)
export const IcInicio = () => <Ico><path d="M4 11l8-7 8 7M6 10v9h12v-9" /></Ico>
export const IcCarteira = () => <Ico><rect x="3" y="6" width="18" height="13" rx="3" /><path d="M16 12.5h2M3 10h18" /></Ico>
export const IcAvisos = () => <Ico><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 21h4" /></Ico>
export const IcGrade = () => <Ico><path d="M4 8h16M4 12h16M4 16h16M8 4v16M16 4v16" /></Ico>
export const IcCenario = () => <Ico><path d="M4 18l5-6 4 3 7-9" /></Ico>
export const IcHistorico = () => <Ico><path d="M4 6h16M4 12h16M4 18h10" /></Ico>
export const IcOk = () => <Ico><path d="M5 12.5l4.5 4.5L19 7.5" /></Ico>
export const IcAlerta = () => <Ico><path d="M12 8v5M12 16.5v.01M10.3 4.5L3.5 17a2 2 0 0 0 1.7 3h13.6a2 2 0 0 0 1.7-3L13.7 4.5a2 2 0 0 0-3.4 0z" /></Ico>
