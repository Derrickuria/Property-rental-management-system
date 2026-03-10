console.log("Rental system loaded");
// Simple card hover enhancement (future-ready)
document.addEventListener("DOMContentLoaded", () => {
    const cards = document.querySelectorAll(".card");

    cards.forEach(card => {
        card.addEventListener("mouseenter", () => {
            card.style.boxShadow = "0 15px 35px rgba(0,0,0,0.08)";
        });

        card.addEventListener("mouseleave", () => {
            card.style.boxShadow = "0 10px 25px rgba(0,0,0,0.05)";
        });
    });
});