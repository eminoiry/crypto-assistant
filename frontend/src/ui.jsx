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
  const proximo = () => setTema((t) => (t === 'auto' ? 'claro' : t === 'claro' ? 'escuro' : 'auto'))
  return [tema, proximo]
}

// <dialog> nativo: foco preso, Esc fecha, clique fora fecha.
export function Dialogo({ aberto, aoFechar, titulo, children }) {
  const ref = useRef(null)
  useEffect(() => {
    const d = ref.current
    if (aberto && !d.open) d.showModal()
    if (!aberto && d.open) d.close()
  }, [aberto])
  const idTitulo = `t-${titulo.replace(/\W+/g, '-')}`
  return (
    <dialog ref={ref} aria-labelledby={idTitulo} onClose={aoFechar} onClick={(e) => e.target === ref.current && aoFechar()}>
      {aberto && (
        <div className="folha">
          <div className="folha-topo">
            <h2 id={idTitulo}>{titulo}</h2>
            <button className="icone-btn" onClick={aoFechar} aria-label="Fechar"><Fechar /></button>
          </div>
          {children}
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
export const Lua = () => (
  <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />
  </svg>
)
