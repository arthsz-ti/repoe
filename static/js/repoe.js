// Pedido ao fornecedor: copiar e abrir no WhatsApp com o texto como ficou depois de editado.
document.addEventListener("click", async (evento) => {
  const pedido = evento.target.closest(".pedido");
  if (!pedido) return;
  const texto = pedido.querySelector("textarea");
  const link = evento.target.closest("[data-whatsapp]");
  if (link) link.href = `https://wa.me/?text=${encodeURIComponent(texto.value)}`;
  const botao = evento.target.closest("[data-copiar]");
  if (!botao) return;
  try {
    await navigator.clipboard.writeText(texto.value);
    botao.textContent = "Copiado";
  } catch {
    texto.select(); // sem https o navegador não deixa copiar sozinho
    botao.textContent = "Selecionado, use Ctrl+C";
  }
  setTimeout(() => { botao.textContent = "Copiar"; }, 2500);
});

document.addEventListener("click", (evento) => {
  if (evento.target.closest("[data-imprimir]")) window.print();
});
