// 渲染进程入口
document.addEventListener('DOMContentLoaded', () => {
  const app = document.getElementById('app');
  if (app) {
    app.innerHTML = `
      <div class="container">
        <h1>🎉 Hello World</h1>
        <p>欢迎使用 Electron!</p>
        <p class="hint">这是一个简单的 Electron Hello World 应用</p>
      </div>
    `;
  }
});