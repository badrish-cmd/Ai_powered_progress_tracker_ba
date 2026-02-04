const ctx = document.getElementById('revenueChart');

if (ctx) {
  new Chart(ctx, {
    type: 'line',
    data: {
      labels: ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],
      datasets: [{
        label: 'Revenue',
        data: [4200, 4800, 4100, 5600, 5100, 6400, 6800],
        borderWidth: 2,
        tension: 0.4
      }]
    }
  });
}
