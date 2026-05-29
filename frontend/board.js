/**
 * board.js — 围棋棋盘 Canvas 渲染与交互
 * 依赖：无外部库，纯原生 Canvas
 */

class GoBoard {
  constructor(canvasId, size = 19, options = {}) {
    this.canvas = document.getElementById(canvasId);
    this.ctx = this.canvas.getContext("2d");
    this.size = size;
    this.stones = Array.from({ length: size }, () => Array(size).fill(0)); // 0=空,1=黑,2=白
    this.lastMove = null;
    this.onMove = options.onMove || null; // 落子回调 (row, col) => void
    this.interactive = options.interactive !== false;
    this.hoverPos = null;
    this.currentPlayer = 1; // 1=黑,2=白
    this.markers = []; // [{row,col,label,color}] 用于教学标注
    this.territory = null; // 死活估算叠加层

    this._initCanvas();
    this._bindEvents();
  }

  // ========== 初始化 ==========

  _initCanvas() {
    const container = this.canvas.parentElement;
    const maxSize = Math.min(container?.clientWidth || 720, window.innerWidth - 40, 720);
    const boardPx = Math.floor(maxSize / this.size) * this.size;
    this.canvas.width = boardPx + 60;
    this.canvas.height = boardPx + 60;
    this.padding = 30;
    this.cellSize = boardPx / (this.size - 1);
    this.stoneRadius = this.cellSize * 0.46;
    this.render();
  }

  _bindEvents() {
    if (!this.interactive) return;
    this.canvas.addEventListener("mousemove", (e) => {
      const pos = this._eventToPos(e);
      this.hoverPos = pos;
      this.render();
    });
    this.canvas.addEventListener("mouseleave", () => {
      this.hoverPos = null;
      this.render();
    });
    this.canvas.addEventListener("click", (e) => {
      const pos = this._eventToPos(e);
      if (pos && this.onMove) {
        this.onMove(pos.row, pos.col);
      }
    });
    // 触摸支持
    this.canvas.addEventListener("touchend", (e) => {
      e.preventDefault();
      const touch = e.changedTouches[0];
      const pos = this._eventToPos(touch);
      if (pos && this.onMove) {
        this.onMove(pos.row, pos.col);
      }
    });
  }

  _eventToPos(e) {
    const rect = this.canvas.getBoundingClientRect();
    const scaleX = this.canvas.width / rect.width;
    const scaleY = this.canvas.height / rect.height;
    const x = (e.clientX - rect.left) * scaleX - this.padding;
    const y = (e.clientY - rect.top) * scaleY - this.padding;
    const col = Math.round(x / this.cellSize);
    const row = Math.round(y / this.cellSize);
    if (col >= 0 && col < this.size && row >= 0 && row < this.size) {
      return { row, col };
    }
    return null;
  }

  // ========== 渲染主函数 ==========

  render() {
    const ctx = this.ctx;
    const { canvas, padding, cellSize, size, stoneRadius } = this;
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    this._drawBackground();
    this._drawGrid();
    this._drawStarPoints();
    this._drawCoordinates();
    this._drawTerritory();
    this._drawStones();
    this._drawMarkers();
    this._drawHover();
    this._drawLastMove();
  }

  _drawBackground() {
    const ctx = this.ctx;
    // 木纹背景色
    const grad = ctx.createLinearGradient(0, 0, this.canvas.width, this.canvas.height);
    grad.addColorStop(0, "#DCB86C");
    grad.addColorStop(0.5, "#C8A055");
    grad.addColorStop(1, "#B8903E");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.roundRect(0, 0, this.canvas.width, this.canvas.height, 8);
    ctx.fill();

    // 棋盘区域略深
    ctx.fillStyle = "rgba(0,0,0,0.04)";
    ctx.fillRect(
      this.padding - this.cellSize * 0.5,
      this.padding - this.cellSize * 0.5,
      (this.size) * this.cellSize,
      (this.size) * this.cellSize
    );
  }

  _drawGrid() {
    const ctx = this.ctx;
    ctx.strokeStyle = "#5a3e1b";
    ctx.lineWidth = 0.8;
    for (let i = 0; i < this.size; i++) {
      const x = this.padding + i * this.cellSize;
      const y = this.padding + i * this.cellSize;
      // 竖线
      ctx.beginPath();
      ctx.moveTo(x, this.padding);
      ctx.lineTo(x, this.padding + (this.size - 1) * this.cellSize);
      ctx.stroke();
      // 横线
      ctx.beginPath();
      ctx.moveTo(this.padding, y);
      ctx.lineTo(this.padding + (this.size - 1) * this.cellSize, y);
      ctx.stroke();
    }
    // 外框加粗
    ctx.lineWidth = 1.5;
    ctx.strokeRect(
      this.padding,
      this.padding,
      (this.size - 1) * this.cellSize,
      (this.size - 1) * this.cellSize
    );
  }

  _drawStarPoints() {
    const ctx = this.ctx;
    const starPoints = this._getStarPoints();
    ctx.fillStyle = "#3d2b0e";
    for (const [r, c] of starPoints) {
      const x = this.padding + c * this.cellSize;
      const y = this.padding + r * this.cellSize;
      ctx.beginPath();
      ctx.arc(x, y, this.cellSize * 0.12, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  _getStarPoints() {
    if (this.size === 19) {
      return [
        [3,3],[3,9],[3,15],[9,3],[9,9],[9,15],[15,3],[15,9],[15,15]
      ];
    } else if (this.size === 13) {
      return [[3,3],[3,9],[6,6],[9,3],[9,9]];
    } else if (this.size === 9) {
      return [[2,2],[2,6],[4,4],[6,2],[6,6]];
    }
    return [];
  }

  _drawCoordinates() {
    const ctx = this.ctx;
    const cols = "ABCDEFGHJKLMNOPQRST";
    const fontSize = Math.max(10, this.cellSize * 0.35);
    ctx.font = `${fontSize}px 'Courier New', monospace`;
    ctx.fillStyle = "#5a3e1b";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (let i = 0; i < this.size; i++) {
      const x = this.padding + i * this.cellSize;
      // 列标（上下）
      ctx.fillText(cols[i], x, this.padding * 0.5);
      ctx.fillText(cols[i], x, this.canvas.height - this.padding * 0.5);
      // 行标（左右）
      const y = this.padding + i * this.cellSize;
      ctx.fillText(this.size - i, this.padding * 0.5, y);
      ctx.fillText(this.size - i, this.canvas.width - this.padding * 0.5, y);
    }
  }

  _drawStones() {
    for (let r = 0; r < this.size; r++) {
      for (let c = 0; c < this.size; c++) {
        if (this.stones[r][c] !== 0) {
          this._drawStone(r, c, this.stones[r][c]);
        }
      }
    }
  }

  _drawStone(row, col, color, alpha = 1.0) {
    const ctx = this.ctx;
    const x = this.padding + col * this.cellSize;
    const y = this.padding + row * this.cellSize;
    const r = this.stoneRadius;

    ctx.save();
    ctx.globalAlpha = alpha;

    if (color === 1) {
      // 黑棋：径向渐变 + 高光
      const grad = ctx.createRadialGradient(x - r*0.3, y - r*0.3, r*0.1, x, y, r);
      grad.addColorStop(0, "#666");
      grad.addColorStop(0.4, "#222");
      grad.addColorStop(1, "#000");
      ctx.fillStyle = grad;
      ctx.shadowColor = "rgba(0,0,0,0.5)";
      ctx.shadowBlur = 4;
      ctx.shadowOffsetX = 2;
      ctx.shadowOffsetY = 2;
    } else {
      // 白棋：径向渐变 + 高光
      const grad = ctx.createRadialGradient(x - r*0.3, y - r*0.3, r*0.1, x, y, r);
      grad.addColorStop(0, "#fff");
      grad.addColorStop(0.5, "#e8e8e8");
      grad.addColorStop(1, "#b0b0b0");
      ctx.fillStyle = grad;
      ctx.shadowColor = "rgba(0,0,0,0.3)";
      ctx.shadowBlur = 4;
      ctx.shadowOffsetX = 2;
      ctx.shadowOffsetY = 2;
    }

    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();

    // 白棋边框
    if (color === 2) {
      ctx.strokeStyle = "rgba(0,0,0,0.15)";
      ctx.lineWidth = 0.5;
      ctx.stroke();
    }

    ctx.restore();
  }

  _drawHover() {
    if (!this.hoverPos) return;
    const { row, col } = this.hoverPos;
    if (this.stones[row][col] !== 0) return;
    this._drawStone(row, col, this.currentPlayer, 0.4);
  }

  _drawLastMove() {
    if (!this.lastMove) return;
    const { row, col, color } = this.lastMove;
    const ctx = this.ctx;
    const x = this.padding + col * this.cellSize;
    const y = this.padding + row * this.cellSize;
    const r = this.stoneRadius * 0.35;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = color === 1 ? "rgba(255,255,255,0.8)" : "rgba(0,0,0,0.6)";
    ctx.fill();
  }

  _drawMarkers() {
    const ctx = this.ctx;
    for (const m of this.markers) {
      const x = this.padding + m.col * this.cellSize;
      const y = this.padding + m.row * this.cellSize;
      ctx.fillStyle = m.color || "#e74c3c";
      ctx.font = `bold ${this.cellSize * 0.4}px sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      // 圆形背景
      ctx.beginPath();
      ctx.arc(x, y, this.cellSize * 0.3, 0, Math.PI * 2);
      ctx.fillStyle = (m.color || "#e74c3c") + "cc";
      ctx.fill();
      ctx.fillStyle = "#fff";
      ctx.fillText(m.label || "●", x, y);
    }
  }

  _drawTerritory() {
    if (!this.territory) return;
    const ctx = this.ctx;
    for (let r = 0; r < this.size; r++) {
      for (let c = 0; c < this.size; c++) {
        const t = this.territory[r]?.[c];
        if (!t) continue;
        const x = this.padding + c * this.cellSize;
        const y = this.padding + r * this.cellSize;
        ctx.fillStyle = t === 1 ? "rgba(0,0,0,0.3)" : "rgba(255,255,255,0.3)";
        ctx.fillRect(
          x - this.cellSize * 0.2, y - this.cellSize * 0.2,
          this.cellSize * 0.4, this.cellSize * 0.4
        );
      }
    }
  }

  // ========== 公共 API ==========

  placeStone(row, col, color) {
    this.stones[row][col] = color;
    this.lastMove = { row, col, color };
    this.render();
  }

  removeStone(row, col) {
    this.stones[row][col] = 0;
    this.render();
  }

  updateFromState(gameState) {
    this.stones = gameState.board.map(row => [...row]);
    this.currentPlayer = gameState.current_player;
    if (gameState.move_count > 0) {
      // lastMove 从外部传入
    }
    this.render();
  }

  setMarkers(markers) {
    this.markers = markers;
    this.render();
  }

  clearMarkers() {
    this.markers = [];
    this.render();
  }

  reset() {
    this.stones = Array.from({ length: this.size }, () => Array(this.size).fill(0));
    this.lastMove = null;
    this.currentPlayer = 1;
    this.markers = [];
    this.territory = null;
    this.render();
  }

  setInteractive(val) {
    this.interactive = val;
  }

  resize() {
    this._initCanvas();
  }
}

// 导出供各页面使用
window.GoBoard = GoBoard;
