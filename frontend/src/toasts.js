// Toasts de aviso. Este módulo é o único dono dos nós dentro da pilha (o React só entrega a lista de avisos).
// Comum sai em 10 s, crítico em 60 s; erro só sai quando é fechado ou aberto. No máximo 5 na tela.
export const MAX = 5
// Falhas de conexão e de envio de ordens. É só da tela: os níveis do robô (e o filtro do Telegram) não mudam.
const ERROS = new Set(['feed_sem_dados', 'erro_interno', 'comando_falhou', 'corretora_divergente', 'corretora_sem_resposta', 'conversao_falhou'])
const TEMPO = { erro: 0, critico: 60000, info: 10000 }
const NOME = { erro: 'Erro', critico: 'Crítico', importante: 'Importante', informativo: 'Informativo' }

export const classe = (a) => (ERROS.has(a.tipo) ? 'erro' : a.nivel === 'critico' ? 'critico' : 'info')
export const chave = (a) => `${a.id}:${a.tempo_ms}` // o id sozinho se repete entre bancos diferentes

/** Quais avisos viram toast agora. `visto` é o maior id já tratado (null na primeira resposta). */
export function escolher(lista, visto, fechados) {
  const maior = lista.reduce((m, a) => Math.max(m, a.id), visto ?? 0)
  let novos = lista
    .filter((a) => !a.lida && !fechados.has(chave(a)) && (visto == null ? classe(a) === 'erro' : a.id > visto))
    .sort((a, b) => a.id - b.id)
  if (novos.length > MAX) { // lote grande: erros e críticos primeiro, o resto pelos mais recentes
    const peso = { erro: 0, critico: 1, info: 2 }
    const cabem = new Set([...novos].sort((a, b) => peso[classe(a)] - peso[classe(b)] || b.id - a.id).slice(0, MAX))
    novos = novos.filter((a) => cabem.has(a) || classe(a) === 'erro')
  }
  return { novos, visto: maior }
}

const svg = (d, cls = '') => `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`
const ICONE = {
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  critico: '<path d="M10.3 4 2.6 18a2 2 0 0 0 1.7 3h15.4a2 2 0 0 0 1.7-3L13.7 4a2 2 0 0 0-3.4 0ZM12 9v4M12 17h.01"/>',
  erro: '<path d="M8 3h8l5 5v8l-5 5H8l-5-5V8ZM9 9l6 6M15 9l-6 6"/>',
}
const lerFechados = () => { try { return JSON.parse(localStorage.getItem('avisosFechados')) || [] } catch { return [] } }

export function criarPilha(pilha, { abrir }) {
  const calmo = matchMedia('(prefers-reduced-motion: reduce)')
  const semMouse = matchMedia('(hover: none)')          // interação: só a setinha
  const emCima = matchMedia('(max-width: 60rem), (hover: none)') // posição: topo da tela
  const ativos = [] // do mais antigo ao mais novo
  const fila = []   // erros e críticos esperando vaga
  const fechados = new Set(lerFechados())
  let visto = null

  const lembrar = (t) => {
    if (t.tipo !== 'erro') return
    fechados.add(chave(t.aviso))
    localStorage.setItem('avisosFechados', JSON.stringify([...fechados].slice(-200)))
  }

  // Mola (amortecimento + resposta): parte do valor atual e herda a velocidade, então dá para agarrar no meio.
  function mola(t, eixo, alvo, { v, amort = 1, resp = 0.35 } = {}, fim) {
    cancelAnimationFrame(t.raf[eixo])
    v ??= t.vel[eixo] ?? 0
    const k = (2 * Math.PI / resp) ** 2, c = 4 * Math.PI * amort / resp
    let x = t.pos[eixo], antes = performance.now()
    const passo = (agora) => {
      const dt = Math.min((agora - antes) / 1000, 1 / 30); antes = agora
      for (let i = 0; i < 4; i++) { v += (-k * (x - alvo) - c * v) * dt / 4; x += v * dt / 4 }
      const parou = Math.abs(x - alvo) < 0.5 && Math.abs(v) < 8
      pintar(t, eixo, parou ? alvo : x)
      t.vel[eixo] = parou ? 0 : v
      if (parou) fim?.(); else t.raf[eixo] = requestAnimationFrame(passo)
    }
    t.raf[eixo] = requestAnimationFrame(passo)
  }
  function pintar(t, eixo, valor) {
    t.pos[eixo] = valor
    t.el.style.transform = `translate(${t.pos.x}px, ${t.pos.y}px)`
    t.el.style.opacity = Math.max(0, 1 - Math.abs(t.pos.x) / 320)
  }
  // Os outros avisos deslizam para o novo lugar em vez de pular (FLIP).
  function reacomodar(mudar) {
    const topo = (t) => pilha.offsetTop + t.el.offsetTop
    const antes = ativos.filter((t) => t.el.isConnected).map((t) => [t, topo(t)])
    mudar()
    for (const [t, y] of antes) {
      if (t.saindo || calmo.matches) continue
      const d = y - topo(t)
      if (d) { pintar(t, 'y', t.pos.y + d); mola(t, 'y', 0, { resp: 0.28 }) }
    }
  }
  // Quem sai deixa de ocupar espaço na hora, parado onde está.
  function soltar(el) {
    const topo = el.offsetTop, base = pilha.offsetHeight - topo - el.offsetHeight
    Object.assign(el.style, { position: 'absolute', left: '0', width: '100%', [emCima.matches ? 'top' : 'bottom']: `${emCima.matches ? topo : base}px` })
  }
  function sair(t, v, sumir) {
    if (t.saindo) return
    parar(t); clearTimeout(t.espera); t.saindo = true
    t.el.classList.add('saindo')
    if (sumir || calmo.matches) Object.values(t.raf).forEach(cancelAnimationFrame)
    reacomodar(() => soltar(t.el))
    ativos.splice(ativos.indexOf(t), 1)
    const remover = () => { t.el.remove(); if (fila.length && ativos.length < MAX) criar(fila.shift()) }
    if (sumir || calmo.matches) t.el.animate([{ opacity: t.el.style.opacity || 1 }, { opacity: 0 }], { duration: 150, fill: 'forwards' }).finished.then(remover, remover)
    // sai pelo mesmo caminho por onde entrou; no arraste, segue o dedo
    else if (emCima.matches && !t.pos.x) mola(t, 'y', -t.el.offsetHeight - 40, {}, remover)
    else mola(t, 'x', t.pos.x < 0 ? -innerWidth : t.el.offsetWidth + 40, { v, resp: 0.3 }, remover)
  }
  // O relógio guarda o que falta: pausar e retomar não reinicia a contagem.
  function parar(t) { if (!t.relogio) return; clearTimeout(t.relogio); t.relogio = 0; t.resta = Math.max(1000, t.resta - (Date.now() - t.desde)) }
  function contar(t) { parar(t); if (!t.resta || t.saindo || document.hidden) return; t.desde = Date.now(); t.relogio = setTimeout(() => sair(t), t.resta) }
  const visibilidade = () => ativos.forEach((t) => (document.hidden ? parar(t) : contar(t)))
  document.addEventListener('visibilitychange', visibilidade)

  function criar(aviso) {
    const tipo = classe(aviso)
    // Fila na tela: o novo entra na ponta e empurra todos. Sem vaga, sai o mais antigo que não seja erro.
    const sobra = ativos.length - (MAX - 1)
    const saem = ativos.filter((t) => t.tipo !== 'erro').slice(0, Math.max(0, sobra))
    if (sobra > saem.length) { if (tipo !== 'info') fila.push(aviso); return } // só erros na tela: espera a vez
    saem.forEach((t) => sair(t, 0, true))

    const el = document.createElement('div')
    el.className = `aviso-t tipo-${tipo}`
    el.setAttribute('role', tipo === 'info' ? 'status' : 'alert')
    el.innerHTML = `<div class="aviso-janela"><div class="aviso-sup">${svg(ICONE[tipo], 'aviso-icone')}<div class="aviso-txt"><div class="aviso-cab"><b></b><span></span></div><div class="aviso-msg"></div></div>${svg('<path d="m9 6 6 6-6 6"/>', 'aviso-chev')}</div><button type="button" class="aviso-ir" aria-label="Abrir avisos">${svg('<path d="M5 12h14M13 6l6 6-6 6"/>')}</button></div><button type="button" class="aviso-x" aria-label="Fechar aviso">${svg('<path d="M6 6l12 12M18 6 6 18"/>')}</button>`
    // texto sempre por textContent: a mensagem pode vir de fora (IA, erro da corretora)
    el.querySelector('b').textContent = tipo === 'erro' ? NOME.erro : NOME[aviso.nivel] ?? NOME.informativo
    el.querySelector('.aviso-cab span').textContent = new Date(aviso.tempo_ms).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
    el.querySelector('.aviso-msg').textContent = aviso.mensagem

    const t = { el, aviso, tipo, resta: TEMPO[tipo], pos: { x: 0, y: 0 }, raf: {}, vel: {} }
    const tinha = ativos.length
    reacomodar(() => pilha[emCima.matches ? 'prepend' : 'append'](el))
    ativos.push(t)
    if (calmo.matches) el.animate([{ opacity: 0 }, { opacity: 1 }], 150)
    else {
      const eixo = emCima.matches ? 'y' : 'x'
      pintar(t, eixo, emCima.matches ? -el.offsetHeight - 40 : el.offsetWidth + 40) // fora da tela, esperando a vaga
      t.espera = setTimeout(() => mola(t, eixo, 0), tinha ? 200 : 0)
    }

    const fechar = () => { lembrar(t); sair(t) }
    const ir = () => { fechar(); abrir(aviso) }
    el.querySelector('.aviso-x').onclick = fechar
    el.querySelector('.aviso-ir').onclick = ir
    el.onpointerenter = () => parar(t); el.onpointerleave = () => contar(t)
    el.onfocusin = () => parar(t); el.onfocusout = () => contar(t)
    el.onkeydown = (e) => { if (e.key === 'Escape') fechar() }
    el.onpointerdown = (e) => {
      if (e.target.closest('button') || e.button || t.saindo) return
      cancelAnimationFrame(t.raf.x); parar(t)
      const x0 = e.clientX - t.pos.x, ini = e.clientX
      let hist = [[e.timeStamp, e.clientX]], arrastou = false
      el.setPointerCapture(e.pointerId)
      el.onpointermove = (m) => {
        if (!arrastou && Math.abs(m.clientX - ini) < 10) return
        arrastou = true
        const x = m.clientX - x0, l = el.offsetWidth
        pintar(t, 'x', x > 0 ? x : (x * l * 0.55) / (l + 0.55 * Math.abs(x))) // direita segue 1:1; esquerda resiste
        hist = [...hist.slice(-4), [m.timeStamp, m.clientX]]
      }
      el.onpointerup = el.onpointercancel = (u) => {
        el.onpointermove = el.onpointerup = el.onpointercancel = null
        if (!arrastou) { if (semMouse.matches && u.type === 'pointerup') ir(); else contar(t); return }
        const [t0, a] = hist[0], v = u.timeStamp - hist.at(-1)[0] > 80 ? 0 : (u.clientX - a) / Math.max(1, u.timeStamp - t0) * 1000
        t.vel.x = 0
        // projeta onde o gesto vai parar (inércia): passou de 40% da largura, sai
        if (u.type === 'pointerup' && t.pos.x + (v / 1000) * 99 > el.offsetWidth * 0.4) { lembrar(t); sair(t, v) }
        else { mola(t, 'x', 0, { v, amort: 0.8, resp: 0.3 }); contar(t) }
      }
    }
    contar(t)
  }

  return {
    atualizar(lista) {
      const r = escolher(lista, visto, fechados)
      visto = r.visto
      const lidos = new Set(lista.filter((a) => a.lida).map(chave))
      for (let i = fila.length - 1; i >= 0; i--) if (lidos.has(chave(fila[i]))) fila.splice(i, 1)
      ativos.filter((t) => lidos.has(chave(t.aviso))).forEach((t) => sair(t, 0, true)) // aberto na página Avisos
      r.novos.forEach(criar)
    },
    destruir() {
      document.removeEventListener('visibilitychange', visibilidade)
      for (const t of ativos) { clearTimeout(t.relogio); clearTimeout(t.espera); Object.values(t.raf).forEach(cancelAnimationFrame) }
      pilha.replaceChildren()
    },
  }
}
