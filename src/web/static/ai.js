// Elemento A: pede a análise da IA por AJAX, para não atrasar os resultados.
// As citações vêm da própria página (data-citacoes, preenchido pelo template),
// por isso o servidor não volta a pesquisar na Gateway.
const box = document.getElementById("ia");
if (box && box.dataset.q) {
  let citacoes = [];
  try { citacoes = JSON.parse(box.dataset.citacoes || "[]"); } catch (e) { /* fica [] */ }
  fetch("/ai/analise", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ q: box.dataset.q, citacoes: citacoes }),
  })
    .then(r => r.json())
    .then(d => { box.textContent = d.texto; })   // textContent: não interpreta HTML da IA
    .catch(() => { box.textContent = "Análise com IA indisponível."; });
}
