import { useEffect, useState } from 'react'
import { put, enviarComando } from './api.js'
import { Chave, Dialogo } from './ui.jsx'

const NIVEIS = [
  ['critico', 'Crítico', 'Stop-Loss, Stop-Gain, robô parado.'],
  ['importante', 'Importante', 'Decisões que esperam por você.'],
  ['informativo', 'Informativo', 'Ordens executadas e resumos.'],
]

export default function Config({ aberto, aoFechar, config, aoMudar, avisar }) {
  const [niveis, setNiveis] = useState(config.telegram_niveis)
  useEffect(() => setNiveis(config.telegram_niveis), [config.telegram_niveis, aberto])

  async function alternarNivel(n, ligado) {
    const novo = ligado ? [...niveis, n] : niveis.filter((x) => x !== n)
    setNiveis(novo)
    const r = await put('/config/telegram-niveis', { niveis: novo })
    if (!r.ok) { setNiveis(niveis); avisar('Não foi possível salvar.') } else aoMudar()
  }
  async function alternarConverter(v) {
    const r = await enviarComando('converter_lucro', { dados: { ligado: v } })
    avisar(r.ok ? (v ? 'Conversão de lucro ligada.' : 'Conversão de lucro desligada.') : r.resultado)
    aoMudar()
  }

  return (
    <Dialogo aberto={aberto} aoFechar={aoFechar} titulo="Configurações">
      <section style={{ display: 'grid', gap: '0.5rem' }}>
        <h3>Modo</h3>
        <div className="chave"><div><div style={{ fontWeight: 600 }}>Simulação</div><div className="ajuda">Modo atual. Nenhum dinheiro real.</div></div><span className="pilula">Ativo</span></div>
        <div className="chave"><div><div style={{ fontWeight: 600, opacity: 0.6 }}>Conta real</div><div className="ajuda">Disponível na Fase 11, depois dos testes na Binance.</div></div><span className="pilula" style={{ opacity: 0.6 }}>Em breve</span></div>
      </section>

      <section style={{ display: 'grid', gap: '0.25rem' }}>
        <h3>Lucro</h3>
        <Chave rotulo="Converter lucro em moeda" descricao="Vende a parte do lucro que sobrou em USDT só quando a operação e o total estão no positivo."
          ligado={config.converter_lucro} aoMudar={alternarConverter} />
      </section>

      <section style={{ display: 'grid', gap: '0.25rem' }}>
        <h3>Avisos no Telegram</h3>
        {NIVEIS.map(([id, nome, desc]) => (
          <Chave key={id} rotulo={nome} descricao={desc} ligado={niveis.includes(id)} aoMudar={(v) => alternarNivel(id, v)} />
        ))}
        <p className="ajuda">Avisos <b>críticos</b> de alta forte sempre vão para o Telegram. O Telegram só avisa e permite <b>pausar</b> o robô; o resto é feito aqui.</p>
        <details>
          <summary style={{ minHeight: 44, display: 'flex', alignItems: 'center', cursor: 'pointer', fontWeight: 600 }}>Como ligar o Telegram, passo a passo</summary>
          <ol style={{ paddingLeft: '1.2rem', display: 'grid', gap: '0.4rem' }}>
            <li>No Telegram, procure por <b>@BotFather</b> e envie <code>/newbot</code>. Escolha um nome e guarde o <b>token</b> que ele devolver.</li>
            <li>Abra a conversa com o seu novo bot e envie uma mensagem qualquer (por exemplo, “oi”).</li>
            <li>No computador, abra o arquivo <code>.env</code> do projeto e preencha <code>TELEGRAM_TOKEN</code> com o token. Nunca mostre esse token a ninguém.</li>
            <li>No terminal, rode <code>python scripts/telegram_chat_id.py</code>. Ele mostra o número da sua conversa; copie para <code>TELEGRAM_CHAT_ID</code> no <code>.env</code>.</li>
            <li>Teste com <code>python scripts/testar_telegram.py</code>. Se a mensagem chegar, reinicie o robô.</li>
          </ol>
        </details>
      </section>

      <section style={{ display: 'grid', gap: '0.5rem' }}>
        <h3>Carteira simulada</h3>
        <dl className="chave-valor">
          <dt>BTC</dt><dd>{config.carteira_paper.BTC}</dd>
          <dt>USDT</dt><dd>{config.carteira_paper.USDT}</dd>
        </dl>
        <p className="ajuda">Só pode mudar antes da primeira operação.</p>
      </section>
    </Dialogo>
  )
}
