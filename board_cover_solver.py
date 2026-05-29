"""
棋盘完美覆盖求解器
使用 Dancing Links (DLX) 算法枚举精确覆盖
五种四格骨牌 (Tetromino)，支持旋转与翻转
"""

import tkinter as tk
from tkinter import ttk, messagebox
from collections import defaultdict
import threading
import time

# ======================== 骨牌定义 ========================

PIECES = {
    'T': [(0, 1), (1, 0), (1, 1), (1, 2)],   # 010 / 111
    'L': [(0, 0), (1, 0), (1, 1), (1, 2)],    # 100 / 111
    'I': [(0, 0), (0, 1), (0, 2), (0, 3)],    # 1111
    'O': [(0, 0), (0, 1), (1, 0), (1, 1)],    # 11 / 11
    'S': [(0, 0), (0, 1), (1, 1), (1, 2)],    # 110 / 011
}

COLORS_HEX = {
    'T': '#B5453A',
    'L': '#D4A017',
    'I': '#27AE60',
    'O': '#2E86C1',
    'S': '#8E44AD',
}

NAMES = {
    'T': '攻击力',
    'L': '攻击速度',
    'I': '协同',
    'O': '耐久度',
    'S': '暴击',
}

SCORE_ORDER = ['T', 'L', 'O', 'S']

TABLE_COLS = [
    ('_IDX',   '序号',    False),
    ('_TOTAL', '总覆盖数', True),
    ('T',      '攻击力',   True),
    ('L',      '攻击速度', True),
    ('O',      '耐久度',   True),
    ('S',      '暴击',     True),
]

ROWS_PER_PAGE = 10
CELL_SIZE = 42

# ======================== 骨牌朝向生成 ========================

def _rot90(cells):
    mr = max(r for r, c in cells)
    return [(c, mr - r) for r, c in cells]

def _flip(cells):
    mc = max(c for r, c in cells)
    return [(r, mc - c) for r, c in cells]

def _norm(cells):
    mr = min(r for r, c in cells)
    mc = min(c for r, c in cells)
    return tuple(sorted((r - mr, c - mc) for r, c in cells))

def _all_orientations(cells):
    seen = set()
    cur = list(cells)
    for _ in range(4):
        seen.add(_norm(cur))
        seen.add(_norm(_flip(cur)))
        cur = _rot90(cur)
    return [list(s) for s in seen]

ORIENTS = {k: _all_orientations(v) for k, v in PIECES.items()}

# ======================== Dancing Links ========================

class _Node:
    __slots__ = ['L', 'R', 'U', 'D', 'C', 'rid']
    def __init__(self):
        self.L = self.R = self.U = self.D = self
        self.C = None
        self.rid = -1

class _Col(_Node):
    __slots__ = ['sz', 'cid']
    def __init__(self, cid):
        super().__init__()
        self.sz = 0
        self.cid = cid
        self.C = self

class DLX:
    def __init__(self, num_cols, row_types, per_type_limit=None):
        self.header = _Node()
        self.header.C = self.header
        self.cols = []
        self._row_types = row_types
        self._per_type_limit = per_type_limit
        prev = self.header
        for i in range(num_cols):
            c = _Col(i)
            c.L, c.R = prev, self.header
            prev.R = c
            self.header.L = c
            prev = c
            self.cols.append(c)

    def add_row(self, rid, col_indices):
        first = prev = None
        for ci in col_indices:
            col = self.cols[ci]
            n = _Node()
            n.C, n.rid = col, rid
            n.U, n.D = col.U, col
            col.U.D = n
            col.U = n
            col.sz += 1
            if first is None:
                first = n
                n.L = n.R = n
            else:
                n.L, n.R = prev, first
                prev.R = n
                first.L = n
            prev = n

    def _cover(self, c):
        c.R.L, c.L.R = c.L, c.R
        i = c.D
        while i is not c:
            j = i.R
            while j is not i:
                j.D.U, j.U.D = j.U, j.D
                j.C.sz -= 1
                j = j.R
            i = i.D

    def _uncover(self, c):
        i = c.U
        while i is not c:
            j = i.L
            while j is not i:
                j.C.sz += 1
                j.D.U = j
                j.U.D = j
                j = j.L
            i = i.U
        c.R.L, c.L.R = c, c

    def solve(self, max_solutions, stop_event=None):
        self._results = []
        self._stack = []
        self._max = max_solutions
        self._stop = stop_event
        self._type_counts = defaultdict(int)
        self._search(0)
        return self._results

    def _search(self, depth):
        if self._stop and self._stop.is_set():
            return
        if len(self._results) >= self._max:
            return
        if self.header.R is self.header:
            self._results.append(list(self._stack))
            return

        best = None
        best_sz = 10 ** 9
        c = self.header.R
        while c is not self.header:
            if c.sz < best_sz:
                best_sz = c.sz
                best = c
                if best_sz <= 1:
                    break
            c = c.R
        if best_sz == 0:
            return

        self._cover(best)
        r = best.D
        while r is not best:
            if len(self._results) >= self._max or (self._stop and self._stop.is_set()):
                break

            ptype = self._row_types.get(r.rid)
            if self._per_type_limit is not None:
                if self._type_counts[ptype] >= self._per_type_limit:
                    r = r.D
                    continue

            self._stack.append(r.rid)
            if self._per_type_limit is not None:
                self._type_counts[ptype] += 1

            j = r.R
            while j is not r:
                self._cover(j.C)
                j = j.R
            self._search(depth + 1)
            j = r.L
            while j is not r:
                self._uncover(j.C)
                j = j.L

            self._stack.pop()
            if self._per_type_limit is not None:
                self._type_counts[ptype] -= 1
            r = r.D
        self._uncover(best)

# ======================== 求解逻辑 ========================

def _build_placements(board):
    active = {(r, c) for r in range(8) for c in range(8) if board[r][c]}
    placements = []
    for ptype, orients in ORIENTS.items():
        for ori in orients:
            for dr in range(8):
                for dc in range(8):
                    cells = [(r + dr, c + dc) for r, c in ori]
                    if all(p in active for p in cells):
                        placements.append((ptype, cells))
    return placements

def solve_board(board, max_solutions, per_type_limit=None, stop_event=None):
    cell_to_idx = {}
    for r in range(8):
        for c in range(8):
            if board[r][c]:
                cell_to_idx[(r, c)] = len(cell_to_idx)
    num_cells = len(cell_to_idx)
    if num_cells == 0 or num_cells % 4 != 0:
        return []
    placements = _build_placements(board)
    if not placements:
        return []
    row_types = {rid: ptype for rid, (ptype, _) in enumerate(placements)}
    dlx = DLX(num_cells, row_types, per_type_limit=per_type_limit)
    for rid, (ptype, cells) in enumerate(placements):
        dlx.add_row(rid, [cell_to_idx[p] for p in cells])
    raw = dlx.solve(max_solutions, stop_event)
    solutions = []
    for sol in raw:
        colored = {}
        for inst_id, rid in enumerate(sol):
            ptype, cells = placements[rid]
            for p in cells:
                colored[p] = (ptype, inst_id)
        solutions.append(colored)
    return solutions

def compute_score(solution, board):
    sc = defaultdict(int)
    DIRS = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    row_active = [0] * 8
    col_active = [0] * 8
    for r in range(8):
        for c in range(8):
            if board[r][c]:
                row_active[r] += 1
                col_active[c] += 1
    for (r, c), (pt, _) in solution.items():
        if pt != 'I':
            sc[pt] += 1
    for (r, c), (pt, _) in solution.items():
        if pt != 'I':
            for dr, dc in DIRS:
                nb = (r + dr, c + dc)
                if nb in solution and solution[nb][0] == 'I':
                    sc[pt] += 1
    for row in range(8):
        if row_active[row] < 4:
            continue
        has_green = False
        others = set()
        for col in range(8):
            if (row, col) in solution:
                pt = solution[(row, col)][0]
                if pt == 'I':
                    has_green = True
                else:
                    others.add(pt)
        if has_green and len(others) == 1:
            sc[others.pop()] += 2
    for col in range(8):
        if col_active[col] < 4:
            continue
        has_green = False
        others = set()
        for row in range(8):
            if (row, col) in solution:
                pt = solution[(row, col)][0]
                if pt == 'I':
                    has_green = True
                else:
                    others.add(pt)
        if has_green and len(others) == 1:
            sc[others.pop()] += 2
    return dict(sc)

# ======================== GUI ========================

class App:
    def __init__(self, root):
        self.root = root
        root.title("独臂铁匠计算器")
        root.resizable(False, False)

        self.board = [[True] * 8 for _ in range(8)]
        self.board_at_solve = None
        self.all_solutions = []
        self.sorted_sols = []
        self.sort_priorities = []
        self.current_page = 0
        self.selected_idx = -1
        self.stop_event = None

        self._build_ui()
        self._draw_setup_board()

    # ==================== UI 构建 ====================

    def _build_ui(self):
        main = tk.Frame(self.root)
        main.pack(padx=10, pady=10)

        top = tk.Frame(main)
        top.pack(fill=tk.X)

        # ---- 左列：棋盘设置 ----
        left = tk.LabelFrame(top, text=" 棋盘设置（点击格子切换） ",
                             font=('Microsoft YaHei', 10))
        left.grid(row=0, column=0, padx=(0, 8), sticky='n')

        bw = CELL_SIZE * 8 + 2
        self.setup_cv = tk.Canvas(left, width=bw, height=bw,
                                  bg='#3C3C3C', highlightthickness=0)
        self.setup_cv.pack(padx=6, pady=(6, 2))
        self.setup_cv.bind("<Button-1>", self._on_click_setup)

        self.count_lbl = tk.Label(left, text="活跃格数: 64",
                                  font=('Microsoft YaHei', 10))
        self.count_lbl.pack(pady=(2, 0))
        self.valid_lbl = tk.Label(left, text="✓ 合法（可整除4）",
                                  fg='green', font=('Microsoft YaHei', 10))
        self.valid_lbl.pack(pady=(0, 4))

        bb = tk.Frame(left)
        bb.pack(pady=(0, 6))
        tk.Button(bb, text="全 选", width=6,
                  command=self._select_all).pack(side=tk.LEFT, padx=3)
        tk.Button(bb, text="全不选", width=6,
                  command=self._clear_all).pack(side=tk.LEFT, padx=3)

        # ---- 右列：控制 + 当前解 + 得分 ----
        right = tk.Frame(top)
        right.grid(row=0, column=1, sticky='n')

        ctrl = tk.LabelFrame(right, text=" 控制 ", font=('Microsoft YaHei', 10))
        ctrl.pack(fill=tk.X, pady=(0, 4))

        r1 = tk.Frame(ctrl)
        r1.pack(fill=tk.X, padx=6, pady=3)
        tk.Label(r1, text="最大解数:", font=('Microsoft YaHei', 9)).pack(side=tk.LEFT)
        self.maxn_var = tk.StringVar(value="1000")
        tk.Entry(r1, textvariable=self.maxn_var, width=10,
                 font=('Consolas', 10)).pack(side=tk.LEFT, padx=6)

        self.limit_var = tk.BooleanVar(value=False)
        tk.Checkbutton(ctrl, text="同色拼图不大于2个",
                       variable=self.limit_var,
                       font=('Microsoft YaHei', 9)).pack(anchor='w', padx=6)

        r2 = tk.Frame(ctrl)
        r2.pack(fill=tk.X, padx=6, pady=3)
        self.solve_btn = tk.Button(r2, text="求  解", width=8,
                                   command=self._on_solve)
        self.solve_btn.pack(side=tk.LEFT)
        self.stop_btn = tk.Button(r2, text="停  止", width=8,
                                  command=self._on_stop, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=6)

        self.status_lbl = tk.Label(ctrl, text="就绪",
                                   font=('Microsoft YaHei', 9), anchor='w')
        self.status_lbl.pack(fill=tk.X, padx=6, pady=(0, 4))

        disp_f = tk.LabelFrame(right, text=" 当前解 ",
                               font=('Microsoft YaHei', 10))
        disp_f.pack(fill=tk.X, pady=(0, 4))
        self.sol_cv = tk.Canvas(disp_f, width=bw, height=bw,
                                bg='#3C3C3C', highlightthickness=0)
        self.sol_cv.pack(padx=6, pady=6)

        score_f = tk.LabelFrame(right, text=" 得分统计 ",
                                font=('Microsoft YaHei', 10))
        score_f.pack(fill=tk.X)
        self.score_txt = tk.Text(score_f, height=6, width=34, state=tk.DISABLED,
                                 font=('Consolas', 11), bg='#F5F5F5', relief=tk.FLAT)
        self.score_txt.pack(padx=6, pady=6)

        # ---- 底部：解列表 ----
        table_lf = tk.LabelFrame(main, text=" 解列表（点击行查看） ",
                                 font=('Microsoft YaHei', 10))
        table_lf.pack(fill=tk.X, pady=(8, 0))
        self._build_table(table_lf)

    # ==================== 表格构建 ====================

    def _build_table(self, parent):
        HDR_FONT = ('Microsoft YaHei', 9, 'bold')
        ARR_FONT = ('Arial', 9)
        self._cell_font = ('Consolas', 10)

        self._col_widths = [50, 80, 70, 80, 70, 60]

        grid = tk.Frame(parent)
        grid.pack(fill=tk.X, padx=4, pady=(4, 0))
        self._table_grid = grid

        for ci, w in enumerate(self._col_widths):
            grid.grid_columnconfigure(ci, weight=1, minsize=w, uniform='tc')

        # -- 表头 (row 0) --
        self._arrow_btns = {}
        for ci, (key, label, sortable) in enumerate(TABLE_COLS):
            hdr = tk.Frame(grid, bg='#D0D0D0')
            hdr.grid(row=0, column=ci, sticky='nsew', padx=1, pady=(0, 2))

            tk.Label(hdr, text=label, font=HDR_FONT,
                     bg='#D0D0D0').pack(side=tk.LEFT, padx=(6, 2), pady=2)

            if sortable:
                up = tk.Button(hdr, text='↑', font=ARR_FONT, fg='#999',
                               width=2, relief=tk.FLAT, bd=0,
                               command=lambda k=key: self._on_sort_click(k, 'asc'))
                up.pack(side=tk.LEFT, padx=0)
                dn = tk.Button(hdr, text='↓', font=ARR_FONT, fg='#999',
                               width=2, relief=tk.FLAT, bd=0,
                               command=lambda k=key: self._on_sort_click(k, 'desc'))
                dn.pack(side=tk.LEFT, padx=0)
                self._arrow_btns[(key, 'asc')] = up
                self._arrow_btns[(key, 'desc')] = dn

        # -- 数据行 (rows 1..ROWS_PER_PAGE) --
        self._cell_labels = []
        for ri in range(ROWS_PER_PAGE):
            row_labels = []
            base_bg = '#FFFFFF' if ri % 2 == 0 else '#F5F5F5'
            for ci in range(len(TABLE_COLS)):
                lbl = tk.Label(grid, text='', font=self._cell_font,
                               bg=base_bg, anchor='center', cursor='hand2')
                lbl.grid(row=ri + 1, column=ci, sticky='nsew', padx=1, ipady=3)
                lbl.bind("<Button-1>",
                         lambda e, idx=ri: self._on_row_click(idx))
                row_labels.append(lbl)
            self._cell_labels.append(row_labels)

        # -- 分页 --
        pag = tk.Frame(parent)
        pag.pack(fill=tk.X, padx=4, pady=4)

        self.prev_pg_btn = tk.Button(pag, text=" ◀ ", command=self._prev_page)
        self.prev_pg_btn.pack(side=tk.LEFT, padx=2)

        self._pg_btns_frame = tk.Frame(pag)
        self._pg_btns_frame.pack(side=tk.LEFT, padx=2)

        self.next_pg_btn = tk.Button(pag, text=" ▶ ", command=self._next_page)
        self.next_pg_btn.pack(side=tk.LEFT, padx=2)

        self._pg_info = tk.Label(pag, text="", font=('Microsoft YaHei', 9))
        self._pg_info.pack(side=tk.LEFT, padx=8)

    # ==================== 棋盘设置 ====================

    def _draw_setup_board(self):
        cv = self.setup_cv
        cv.delete("all")
        cs = CELL_SIZE
        cnt = 0
        for r in range(8):
            for c in range(8):
                x0, y0 = c * cs + 1, r * cs + 1
                active = self.board[r][c]
                if active:
                    cnt += 1
                fill = "#1A1A1A" if active else "#808080"
                cv.create_rectangle(x0, y0, x0 + cs, y0 + cs,
                                    fill=fill, outline='#555')
        self.count_lbl.config(text=f"活跃格数: {cnt}")
        if cnt > 0 and cnt % 4 == 0:
            self.valid_lbl.config(text="✓ 合法（可整除4）", fg='green')
        elif cnt == 0:
            self.valid_lbl.config(text="✗ 无活跃格子", fg='red')
        else:
            self.valid_lbl.config(
                text=f"✗ {cnt} 不能整除4，无法覆盖", fg='red')

    def _on_click_setup(self, event):
        cs = CELL_SIZE
        col = (event.x - 1) // cs
        row = (event.y - 1) // cs
        if 0 <= row < 8 and 0 <= col < 8:
            self.board[row][col] = not self.board[row][col]
            self._draw_setup_board()

    def _select_all(self):
        self.board = [[True] * 8 for _ in range(8)]
        self._draw_setup_board()

    def _clear_all(self):
        self.board = [[False] * 8 for _ in range(8)]
        self._draw_setup_board()

    # ==================== 求解 ====================

    def _on_solve(self):
        cnt = sum(self.board[r][c] for r in range(8) for c in range(8))
        if cnt == 0:
            messagebox.showwarning("提示", "棋盘没有活跃格子")
            return
        if cnt % 4 != 0:
            messagebox.showwarning("提示",
                f"活跃格数 {cnt} 不是4的倍数，无法完美覆盖")
            return
        try:
            maxn = int(self.maxn_var.get())
            if maxn <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("提示", "请输入正整数作为最大解数")
            return

        self.solve_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.status_lbl.config(text="求解中...")
        self.stop_event = threading.Event()

        board_copy = [row[:] for row in self.board]
        limit = 2 if self.limit_var.get() else None
        t0 = time.time()

        def worker():
            sols = solve_board(board_copy, maxn, limit, self.stop_event)
            elapsed = time.time() - t0
            self.root.after(0, lambda: self._on_done(sols, elapsed, board_copy))

        threading.Thread(target=worker, daemon=True).start()

    def _on_stop(self):
        if self.stop_event:
            self.stop_event.set()

    def _on_done(self, solutions, elapsed, board_snap):
        self.solve_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.board_at_solve = board_snap

        self.all_solutions = [
            (sol, compute_score(sol, board_snap)) for sol in solutions
        ]

        if not solutions:
            self.status_lbl.config(text=f"无解（耗时 {elapsed:.2f}s）")
            self.sorted_sols = []
            self.selected_idx = -1
            self.current_page = 0
            self.sol_cv.delete("all")
            self._clear_score()
            self._refresh_table()
            return

        self.status_lbl.config(
            text=f"共 {len(solutions)} 个解（耗时 {elapsed:.2f}s）")
        self.selected_idx = -1
        self._apply_sort()

    # ==================== 排序逻辑 ====================

    def _on_sort_click(self, col_key, direction):
        for i, (k, d) in enumerate(self.sort_priorities):
            if k == col_key:
                if d == direction:
                    self.sort_priorities.pop(i)
                else:
                    self.sort_priorities[i] = (col_key, direction)
                self._apply_sort()
                return
        self.sort_priorities.append((col_key, direction))
        self._apply_sort()

    def _apply_sort(self):
        if not self.sort_priorities:
            self.sorted_sols = list(self.all_solutions)
        else:
            def key_fn(item):
                _, sc = item
                total = sum(sc.get(k, 0) for k in SCORE_ORDER)
                vals = dict(sc)
                vals['_TOTAL'] = total
                return tuple(
                    vals.get(ck, 0) if d == 'asc' else -vals.get(ck, 0)
                    for ck, d in self.sort_priorities
                )
            self.sorted_sols = sorted(self.all_solutions, key=key_fn)

        self.current_page = 0
        self.selected_idx = -1
        self._update_arrows()
        self._refresh_table()

    def _update_arrows(self):
        for (key, direction), btn in self._arrow_btns.items():
            priority = 0
            for i, (k, d) in enumerate(self.sort_priorities):
                if k == key and d == direction:
                    priority = i + 1
                    break
            arrow = '↑' if direction == 'asc' else '↓'
            if priority > 0:
                btn.config(text=f"{arrow}{priority}", fg='#0066CC',
                           font=('Arial', 9, 'bold'))
            else:
                btn.config(text=arrow, fg='#999',
                           font=('Arial', 9))

    # ==================== 表格刷新 ====================

    def _refresh_table(self):
        n = len(self.sorted_sols)
        total_pages = max(1, (n + ROWS_PER_PAGE - 1) // ROWS_PER_PAGE)
        self.current_page = max(0, min(self.current_page, total_pages - 1))
        start = self.current_page * ROWS_PER_PAGE

        for ri in range(ROWS_PER_PAGE):
            gi = start + ri
            labels = self._cell_labels[ri]
            if gi < n:
                _, sc = self.sorted_sols[gi]
                total = sum(sc.get(k, 0) for k in SCORE_ORDER)
                vals = [str(gi + 1), str(total),
                        str(sc.get('T', 0)), str(sc.get('L', 0)),
                        str(sc.get('O', 0)), str(sc.get('S', 0))]
                is_sel = gi == self.selected_idx
                bg = '#CCE5FF' if is_sel else (
                    '#FFFFFF' if ri % 2 == 0 else '#F5F5F5')
                for ci, lbl in enumerate(labels):
                    lbl.config(text=vals[ci], bg=bg)
            else:
                bg = '#FFFFFF' if ri % 2 == 0 else '#F5F5F5'
                for lbl in labels:
                    lbl.config(text='', bg=bg)

        self._refresh_pagination(n, total_pages)

    def _refresh_pagination(self, n, total_pages):
        for w in self._pg_btns_frame.winfo_children():
            w.destroy()

        self.prev_pg_btn.config(
            state=tk.NORMAL if self.current_page > 0 else tk.DISABLED)
        self.next_pg_btn.config(
            state=tk.NORMAL if self.current_page < total_pages - 1
            else tk.DISABLED)

        if n == 0:
            self._pg_info.config(text="无数据")
            return

        self._pg_info.config(
            text=f"共 {n} 条  第 {self.current_page + 1}/{total_pages} 页")

        if total_pages <= 9:
            pages = list(range(total_pages))
        else:
            ps = {0, total_pages - 1}
            for p in range(max(0, self.current_page - 2),
                           min(total_pages, self.current_page + 3)):
                ps.add(p)
            pages = sorted(ps)

        prev = -1
        for p in pages:
            if prev >= 0 and p - prev > 1:
                tk.Label(self._pg_btns_frame, text="…",
                         font=('Arial', 9)).pack(side=tk.LEFT, padx=1)
            cur = p == self.current_page
            tk.Button(
                self._pg_btns_frame, text=str(p + 1), width=3,
                font=('Arial', 9, 'bold' if cur else ''),
                relief=tk.SUNKEN if cur else tk.RAISED,
                command=lambda pg=p: self._goto_page(pg)
            ).pack(side=tk.LEFT, padx=1)
            prev = p

    def _prev_page(self):
        if self.current_page > 0:
            self.current_page -= 1
            self._refresh_table()

    def _next_page(self):
        n = len(self.sorted_sols)
        tp = max(1, (n + ROWS_PER_PAGE - 1) // ROWS_PER_PAGE)
        if self.current_page < tp - 1:
            self.current_page += 1
            self._refresh_table()

    def _goto_page(self, p):
        self.current_page = p
        self._refresh_table()

    # ==================== 行点击 ====================

    def _on_row_click(self, page_row):
        gi = self.current_page * ROWS_PER_PAGE + page_row
        if gi >= len(self.sorted_sols):
            return
        self.selected_idx = gi
        sol, scores = self.sorted_sols[gi]
        self._draw_solution(sol)
        self._show_scores(scores)
        self._refresh_table()

    # ==================== 绘制解 ====================

    def _draw_solution(self, solution):
        cv = self.sol_cv
        cv.delete("all")
        cs = CELL_SIZE
        DIRS = [(0, 1), (1, 0), (0, -1), (-1, 0)]
        board = self.board_at_solve or self.board

        for r in range(8):
            for c in range(8):
                x0, y0 = c * cs + 1, r * cs + 1
                if (r, c) in solution:
                    pt, inst = solution[(r, c)]
                    cv.create_rectangle(x0, y0, x0 + cs, y0 + cs,
                                        fill=COLORS_HEX[pt], outline='')
                    for dr, dc in DIRS:
                        nr, nc = r + dr, c + dc
                        draw = ((nr, nc) not in solution
                                or solution[(nr, nc)][1] != inst)
                        if draw:
                            if dr == -1:
                                cv.create_line(x0, y0, x0+cs, y0,
                                               fill='#1A1A1A', width=2)
                            elif dr == 1:
                                cv.create_line(x0, y0+cs, x0+cs, y0+cs,
                                               fill='#1A1A1A', width=2)
                            elif dc == -1:
                                cv.create_line(x0, y0, x0, y0+cs,
                                               fill='#1A1A1A', width=2)
                            elif dc == 1:
                                cv.create_line(x0+cs, y0, x0+cs, y0+cs,
                                               fill='#1A1A1A', width=2)
                elif board[r][c]:
                    cv.create_rectangle(x0, y0, x0+cs, y0+cs,
                                        fill='#1A1A1A', outline='#444')
                else:
                    cv.create_rectangle(x0, y0, x0+cs, y0+cs,
                                        fill='#808080', outline='#666')

    # ==================== 得分显示 ====================

    def _show_scores(self, scores):
        t = self.score_txt
        t.config(state=tk.NORMAL)
        t.delete("1.0", tk.END)
        total = 0
        for k in SCORE_ORDER:
            v = scores.get(k, 0)
            total += v
            t.insert(tk.END, f"  {NAMES[k]:<8s}  {v}\n")
        t.insert(tk.END, f"  {'总覆盖数':<6s}  {total}\n")
        t.config(state=tk.DISABLED)

    def _clear_score(self):
        t = self.score_txt
        t.config(state=tk.NORMAL)
        t.delete("1.0", tk.END)
        t.config(state=tk.DISABLED)

# ======================== 入口 ========================

def main():
    root = tk.Tk()
    App(root)
    root.mainloop()

if __name__ == "__main__":
    main()
