// Elemento B: estatísticas em tempo real.
// Liga ao WebSocket /ws/stats e redesenha a secção sempre que o servidor manda um estado novo.
// Não há setInterval: o servidor só manda quando algo muda (push). O setTimeout do onclose
// só serve para voltar a ligar se a ligação cair, não para pedir dados.
(function () {
  const estado = document.getElementById("stats-estado");
  const top = document.getElementById("stats-top");
  const corpo = document.querySelector("#stats-barrels tbody");
  if (!estado || !top || !corpo) return;           // página sem a secção de estatísticas

  const URL_WS = (location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws/stats";

  // cria um elemento com texto (textContent: as pesquisas vêm dos utilizadores, não se interpreta HTML)
  function el(tag, texto) {
    const e = document.createElement(tag);
    e.textContent = texto;
    return e;
  }

  function linha(celulas) {
    const tr = document.createElement("tr");
    celulas.forEach(c => tr.appendChild(el("td", c)));
    return tr;
  }

  // Top 10 em barras. Os <li> de cada pesquisa são reaproveitados entre mensagens
  // (em vez de recriados), para a barra crescer com animação em vez de saltar.
  const linhas = new Map();                          // pesquisa -> <li> (span texto, b contagem, i barra)

  function desenharTop(lista) {
    const max = Math.max(...lista.map(q => q.count), 1);
    const visiveis = new Set();
    const itens = lista.map(q => {
      visiveis.add(q.query);
      let li = linhas.get(q.query);
      const nova = !li;
      if (nova) {
        li = document.createElement("li");
        li.append(el("span", q.query), el("b", ""), document.createElement("i"));
        linhas.set(q.query, li);
      }
      const num = li.children[1];
      if (!nova && num.textContent !== String(q.count)) {
        li.classList.remove("sobe");                  // reinicia a animação "acabou de mudar"
        void li.offsetWidth;
        li.classList.add("sobe");
      }
      num.textContent = q.count;
      return [li, (100 * q.count / max) + "%"];
    });
    for (const q of linhas.keys()) if (!visiveis.has(q)) linhas.delete(q);   // saiu do top 10
    top.replaceChildren(...itens.map(([li]) => li));
    // só depois de estarem na página: as barras novas crescem a partir de 0
    requestAnimationFrame(() => itens.forEach(([li, w]) => { li.children[2].style.width = w; }));
  }

  function desenhar(s) {
    if (s.gateway_em_baixo) {
      estado.textContent = "Gateway indisponível, a tentar de novo...";
      return;
    }
    estado.textContent = "ao vivo";

    // 10 pesquisas mais comuns, em barras
    if (s.top_queries.length) {
      desenharTop(s.top_queries);
    } else {
      linhas.clear();
      const li = el("li", "ainda não houve pesquisas");
      li.className = "vazio";
      top.replaceChildren(li);
    }

    // Barrels ativos (os que estão em SYNCING ou em baixo não contam)
    const ativos = s.barrels.filter(b => b.up && b.state === "ACTIVE");
    if (ativos.length) {
      corpo.replaceChildren(...ativos.map(b => linha([
        b.id, b.pages, b.words, b.avg_response_tenths.toFixed(2), b.searches])));
    } else {
      const tr = linha(["nenhum Barrel ativo"]);
      tr.firstChild.colSpan = 5;
      corpo.replaceChildren(tr);
    }
  }

  function ligar() {
    const ws = new WebSocket(URL_WS);
    ws.onmessage = (e) => desenhar(JSON.parse(e.data));
    ws.onclose = () => {                             // servidor Web reiniciou ou a rede caiu
      estado.textContent = "ligação perdida, a religar...";
      setTimeout(ligar, 2000);
    };
  }

  ligar();
})();
