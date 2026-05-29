"""
围棋核心规则判定：落子、提子、打劫、胜负估算。
棋盘用二维列表表示：0=空, 1=黑, 2=白
"""
from typing import List, Tuple, Optional, Dict, Set
import copy


class GoBoard:
    def __init__(self, size: int = 19):
        self.size = size
        self.board: List[List[int]] = [[0] * size for _ in range(size)]
        self.current_player: int = 1  # 1=黑, 2=白
        self.ko_point: Optional[Tuple[int, int]] = None  # 打劫禁入点
        self.captures: Dict[int, int] = {1: 0, 2: 0}  # 各方提子数
        self.move_history: List[dict] = []
        self.passed: Dict[int, bool] = {1: False, 2: False}

    # ---------- 基础工具 ----------

    def in_bounds(self, r: int, c: int) -> bool:
        return 0 <= r < self.size and 0 <= c < self.size

    def neighbors(self, r: int, c: int) -> List[Tuple[int, int]]:
        result = []
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nr, nc = r + dr, c + dc
            if self.in_bounds(nr, nc):
                result.append((nr, nc))
        return result

    def get_group(self, r: int, c: int) -> Set[Tuple[int, int]]:
        """获取 (r,c) 所在的连通同色棋群。"""
        color = self.board[r][c]
        if color == 0:
            return set()
        group = set()
        stack = [(r, c)]
        while stack:
            pos = stack.pop()
            if pos in group:
                continue
            group.add(pos)
            for nr, nc in self.neighbors(*pos):
                if self.board[nr][nc] == color and (nr, nc) not in group:
                    stack.append((nr, nc))
        return group

    def get_liberties(self, group: Set[Tuple[int, int]]) -> Set[Tuple[int, int]]:
        """计算棋群的气。"""
        liberties = set()
        for r, c in group:
            for nr, nc in self.neighbors(r, c):
                if self.board[nr][nc] == 0:
                    liberties.add((nr, nc))
        return liberties

    # ---------- 落子逻辑 ----------

    def is_valid_move(self, r: int, c: int, color: int) -> Tuple[bool, str]:
        """检查落子合法性，返回 (是否合法, 原因)。"""
        if not self.in_bounds(r, c):
            return False, "越界"
        if self.board[r][c] != 0:
            return False, "此处已有棋子"
        if self.ko_point == (r, c):
            return False, "打劫禁入点"

        # 模拟落子后检查气
        test_board = copy.deepcopy(self.board)
        test_board[r][c] = color

        # 先提对方被围的棋群
        opponent = 3 - color
        for nr, nc in self.neighbors(r, c):
            if test_board[nr][nc] == opponent:
                opp_group = self._get_group_on(test_board, nr, nc)
                opp_libs = self._get_liberties_on(test_board, opp_group)
                if len(opp_libs) == 0:
                    for pr, pc in opp_group:
                        test_board[pr][pc] = 0

        # 检查己方是否有气（自杀判定）
        own_group = self._get_group_on(test_board, r, c)
        own_libs = self._get_liberties_on(test_board, own_group)
        if len(own_libs) == 0:
            return False, "自杀禁手"

        return True, "合法"

    def place_stone(self, r: int, c: int) -> Tuple[bool, str, List[Tuple[int, int]]]:
        """
        落子。返回 (成功, 消息, 被提掉的对方棋子列表)。
        成功时自动切换当前玩家。
        """
        color = self.current_player
        valid, reason = self.is_valid_move(r, c, color)
        if not valid:
            return False, reason, []

        self.board[r][c] = color
        opponent = 3 - color
        captured = []
        potential_ko = None

        # 提子
        for nr, nc in self.neighbors(r, c):
            if self.board[nr][nc] == opponent:
                opp_group = self.get_group(nr, nc)
                if len(self.get_liberties(opp_group)) == 0:
                    for pr, pc in opp_group:
                        self.board[pr][pc] = 0
                        captured.append((pr, pc))
                    self.captures[color] += len(opp_group)
                    if len(opp_group) == 1:
                        potential_ko = list(opp_group)[0]

        # 打劫判定（提单子且己方也是单子棋群只剩一气）
        if potential_ko:
            own_group = self.get_group(r, c)
            own_libs = self.get_liberties(own_group)
            if len(own_group) == 1 and len(own_libs) == 1:
                self.ko_point = potential_ko
            else:
                self.ko_point = None
        else:
            self.ko_point = None

        # 记录历史
        self.move_history.append({
            "player": color,
            "row": r,
            "col": c,
            "captured": captured,
            "ko": self.ko_point,
        })
        self.passed[color] = False
        self.current_player = opponent
        return True, f"{'黑' if color == 1 else '白'}棋落子 ({r},{c})", captured

    def pass_turn(self) -> bool:
        """虚手。两连续虚手则游戏结束。"""
        color = self.current_player
        opponent = 3 - color
        self.passed[color] = True
        self.ko_point = None
        self.move_history.append({"player": color, "pass": True})
        self.current_player = opponent
        # 双方都 pass → 游戏结束
        return self.passed[1] and self.passed[2]

    # ---------- 胜负估算（数目法简化版） ----------

    def estimate_score(self, komi: float = 6.5) -> Dict:
        """
        简单数目法：统计各方实际占领的交叉点（地）+ 提子数。
        territory[0]=黑地, territory[1]=白地, territory[2]=争议地
        """
        visited = [[False] * self.size for _ in range(self.size)]
        black_territory = 0
        white_territory = 0

        for r in range(self.size):
            for c in range(self.size):
                if visited[r][c] or self.board[r][c] != 0:
                    visited[r][c] = True
                    continue
                # BFS 找空交叉点连通区域
                region = []
                borders = set()
                stack = [(r, c)]
                while stack:
                    pr, pc = stack.pop()
                    if visited[pr][pc]:
                        continue
                    visited[pr][pc] = True
                    if self.board[pr][pc] == 0:
                        region.append((pr, pc))
                        for nr, nc in self.neighbors(pr, pc):
                            if not visited[nr][nc]:
                                stack.append((nr, nc))
                    else:
                        borders.add(self.board[pr][pc])

                if len(borders) == 1:
                    owner = list(borders)[0]
                    if owner == 1:
                        black_territory += len(region)
                    else:
                        white_territory += len(region)

        black_score = black_territory + self.captures[1]
        white_score = white_territory + self.captures[2] + komi
        winner = "黑" if black_score > white_score else "白"
        return {
            "black_territory": black_territory,
            "white_territory": white_territory,
            "black_captures": self.captures[1],
            "white_captures": self.captures[2],
            "black_score": black_score,
            "white_score": white_score,
            "komi": komi,
            "winner": winner,
        }

    # ---------- 序列化 ----------

    def to_dict(self) -> dict:
        return {
            "size": self.size,
            "board": self.board,
            "current_player": self.current_player,
            "ko_point": list(self.ko_point) if self.ko_point else None,
            "captures": self.captures,
            "move_count": len(self.move_history),
        }

    def coord_to_rc(self, coord: str) -> Optional[Tuple[int, int]]:
        """
        将棋盘坐标（如 'D4'）转换为 (row, col)。
        列: A-T（跳过I），行: 1-19 从下到上
        """
        coord = coord.strip().upper()
        if coord == "PASS":
            return None
        if len(coord) < 2:
            return None
        col_char = coord[0]
        cols = "ABCDEFGHJKLMNOPQRST"  # 跳过I
        if col_char not in cols:
            return None
        col = cols.index(col_char)
        try:
            row = int(coord[1:]) - 1
        except ValueError:
            return None
        if not self.in_bounds(row, col):
            return None
        return (row, col)

    def rc_to_coord(self, r: int, c: int) -> str:
        cols = "ABCDEFGHJKLMNOPQRST"
        return f"{cols[c]}{r + 1}"

    # ---------- 私有辅助（用于模拟棋盘） ----------

    def _get_group_on(self, board, r, c):
        color = board[r][c]
        group = set()
        stack = [(r, c)]
        while stack:
            pos = stack.pop()
            if pos in group:
                continue
            group.add(pos)
            pr, pc = pos
            for nr, nc in self.neighbors(pr, pc):
                if board[nr][nc] == color and (nr, nc) not in group:
                    stack.append((nr, nc))
        return group

    def _get_liberties_on(self, board, group):
        libs = set()
        for r, c in group:
            for nr, nc in self.neighbors(r, c):
                if board[nr][nc] == 0:
                    libs.add((nr, nc))
        return libs


# ===== 全局游戏房间管理（用于局域网对战） =====
class GameRoom:
    def __init__(self, room_id: str, size: int = 19):
        self.room_id = room_id
        self.board = GoBoard(size)
        self.players: Dict[str, int] = {}  # websocket_id -> color (1 or 2)
        self.observers: List = []
        self.status: str = "waiting"  # waiting / playing / finished
        self.result: Optional[dict] = None

    def join(self, player_id: str) -> Optional[int]:
        """加入房间，返回分配的颜色（1=黑,2=白），满了返回None。"""
        if len(self.players) >= 2:
            return None
        color = 1 if not self.players else 2
        self.players[player_id] = color
        if len(self.players) == 2:
            self.status = "playing"
        return color

    def leave(self, player_id: str):
        if player_id in self.players:
            del self.players[player_id]
            if self.status == "playing":
                self.status = "waiting"
