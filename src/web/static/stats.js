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

  function desenhar(s) {
    if (s.gateway_em_baixo) {
      estado.textContent = "Gateway indisponível, a tentar de novo...";
      return;
    }
    estado.textContent = "ao vivo";

    // 10 pesquisas mais comuns
    if (s.top_queries.length) {
      top.replaceChildren(...s.top_queries.map(q => el("li", `${q.query} (${q.count})`)));
    } else {
      top.replaceChildren(el("li", "ainda não houve pesquisas"));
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
