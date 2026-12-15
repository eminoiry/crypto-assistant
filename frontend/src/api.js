export async function get(url) {
  const r = await fetch(url)
  if (!r.ok) throw new Error(String(r.status))
  return r.json()
}

export async function post(url, corpo) {
  const r = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(corpo ?? {}) })
  let dados = null
  try { dados = await r.json() } catch { /* sem corpo */ }
  return { ok: r.ok, status: r.status, dados }
}

export async function put(url, corpo) {
  const r = await fetch(url, { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(corpo) })
  return { ok: r.ok, dados: await r.json().catch(() => null) }
}

// 422 da API -> { campo: mensagem } para mostrar o erro junto do campo.
export function errosPorCampo(dados) {
  const saida = {}
  for (const e of dados?.detail ?? []) {
    if (typeof e === 'string') { saida._geral = e; continue }
    const campo = e.loc?.[e.loc.length - 1]
    saida[campo] = (e.msg ?? '').replace(/^Value error, /, '')
  }
  return saida
}

// Os comandos rodam no motor, de forma assíncrona: envia e espera o resultado.
export async function enviarComando(tipo, { dados, operacao, evento_id, url = '/comandos', corpo } = {}) {
  const r = await post(url, corpo ?? { tipo, dados, operacao, evento_id })
  if (!r.ok) return { ok: false, resultado: 'Pedido inválido.', status: r.status, dados: r.dados }
  const id = r.dados.id
  for (let i = 0; i < 40; i++) {
    await new Promise((res) => setTimeout(res, 500))
    try {
      const c = await get(`/comandos/${id}`)
      if (c.aplicado) return { ok: c.ok, resultado: c.resultado }
    } catch { /* tenta de novo */ }
  }
  return { ok: false, resultado: 'O robô não respondeu a tempo. Veja se ele está ativo.' }
}
