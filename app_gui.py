import tkinter as tk
from tkinter import ttk, messagebox
from dataclasses import dataclass, field
from typing import List, Dict, Optional
import copy


@dataclass
class Process:
    pid: str
    size: int
    arrival: int
    burst: int
    remaining: int = field(init=False)
    allocated: bool = False
    start_address: Optional[int] = None
    end_address: Optional[int] = None
    completion: int = 0
    turnaround: int = 0
    waiting: int = 0

    def __post_init__(self):
        self.remaining = self.burst


# =========================
# Memory Management
# =========================

def allocate_memory(processes: List[Process], memory_size: int, algorithm: str):
    processes = copy.deepcopy(processes)
    free_blocks = [{"start": 0, "size": memory_size}]
    layout = []
    next_index = 0

    for p in processes:
        selected = None

        if algorithm == "First Fit":
            for i, block in enumerate(free_blocks):
                if block["size"] >= p.size:
                    selected = i
                    break

        elif algorithm == "Next Fit":
            if free_blocks:
                n = len(free_blocks)
                for step in range(n):
                    i = (next_index + step) % n
                    if free_blocks[i]["size"] >= p.size:
                        selected = i
                        next_index = i
                        break

        elif algorithm == "Best Fit":
            best = None
            for i, block in enumerate(free_blocks):
                if block["size"] >= p.size:
                    if best is None or block["size"] < best:
                        best = block["size"]
                        selected = i

        elif algorithm == "Worst Fit":
            worst = -1
            for i, block in enumerate(free_blocks):
                if block["size"] >= p.size and block["size"] > worst:
                    worst = block["size"]
                    selected = i

        if selected is not None:
            block = free_blocks[selected]
            p.allocated = True
            p.start_address = block["start"]
            p.end_address = block["start"] + p.size

            layout.append({
                "pid": p.pid,
                "start": p.start_address,
                "size": p.size,
                "type": "process"
            })

            block["start"] += p.size
            block["size"] -= p.size

            if block["size"] == 0:
                free_blocks.pop(selected)
                if algorithm == "Next Fit" and free_blocks:
                    next_index = selected % len(free_blocks)

    for block in free_blocks:
        layout.append({
            "pid": "Free",
            "start": block["start"],
            "size": block["size"],
            "type": "free"
        })

    layout.sort(key=lambda x: x["start"])

    accepted = [p for p in processes if p.allocated]
    rejected = [p for p in processes if not p.allocated]

    used = sum(p.size for p in accepted)
    free = memory_size - used
    largest_free = max([b["size"] for b in free_blocks], default=0)
    fragmentation = free - largest_free if free > 0 else 0
    utilization = (used / memory_size) * 100 if memory_size > 0 else 0

    metrics = {
        "used": used,
        "free": free,
        "fragmentation": fragmentation,
        "utilization": utilization,
        "accepted_count": len(accepted),
        "rejected_count": len(rejected)
    }

    return layout, accepted, rejected, metrics


def suggest_memory_algorithm(processes: List[Process], memory_size: int):
    algorithms = ["First Fit", "Next Fit", "Best Fit", "Worst Fit"]
    best_alg = None
    best_score = -10**9
    results = {}

    for alg in algorithms:
        _, _, _, m = allocate_memory(processes, memory_size, alg)
        score = (
            m["accepted_count"] * 1000
            + m["utilization"] * 10
            - m["fragmentation"] * 2
            - m["rejected_count"] * 500
        )
        results[alg] = m

        if score > best_score:
            best_score = score
            best_alg = alg

    return best_alg, results


# =========================
# CPU Scheduling
# =========================

def calculate_cpu_metrics(processes, gantt):
    if not processes:
        return {"avg_waiting": 0, "avg_turnaround": 0, "utilization": 0}

    avg_w = sum(p.waiting for p in processes) / len(processes)
    avg_t = sum(p.turnaround for p in processes) / len(processes)

    if not gantt:
        util = 0
    else:
        total_time = gantt[-1]["end"] - gantt[0]["start"]
        busy = sum(g["end"] - g["start"] for g in gantt if g["pid"] != "Idle")
        util = (busy / total_time) * 100 if total_time > 0 else 0

    return {"avg_waiting": avg_w, "avg_turnaround": avg_t, "utilization": util}


def fcfs(processes: List[Process]):
    processes = copy.deepcopy(processes)
    processes.sort(key=lambda p: (p.arrival, p.pid))

    time = 0
    gantt = []

    for p in processes:
        if time < p.arrival:
            gantt.append({"pid": "Idle", "start": time, "end": p.arrival})
            time = p.arrival

        start = time
        end = time + p.burst
        gantt.append({"pid": p.pid, "start": start, "end": end})

        p.completion = end
        p.turnaround = p.completion - p.arrival
        p.waiting = p.turnaround - p.burst
        time = end

    processes.sort(key=lambda p: p.pid)
    return gantt, processes, calculate_cpu_metrics(processes, gantt)


def sjf(processes: List[Process]):
    processes = copy.deepcopy(processes)
    remaining = sorted(processes, key=lambda p: (p.arrival, p.burst))
    ready = []
    completed = []
    time = 0
    gantt = []

    while len(completed) < len(processes):
        for p in remaining[:]:
            if p.arrival <= time:
                ready.append(p)
                remaining.remove(p)

        if not ready:
            if remaining:
                next_time = remaining[0].arrival
                gantt.append({"pid": "Idle", "start": time, "end": next_time})
                time = next_time
            continue

        ready.sort(key=lambda p: (p.burst, p.arrival, p.pid))
        p = ready.pop(0)

        start = time
        end = time + p.burst
        gantt.append({"pid": p.pid, "start": start, "end": end})

        p.completion = end
        p.turnaround = p.completion - p.arrival
        p.waiting = p.turnaround - p.burst
        time = end
        completed.append(p)

    processes.sort(key=lambda p: p.pid)
    return gantt, processes, calculate_cpu_metrics(processes, gantt)


def round_robin(processes: List[Process], quantum: int):
    processes = copy.deepcopy(processes)

    for p in processes:
        p.remaining = p.burst

    processes_sorted = sorted(processes, key=lambda p: (p.arrival, p.pid))
    ready = []
    gantt = []
    time = 0
    index = 0
    finished = 0
    n = len(processes_sorted)

    while finished < n:
        while index < n and processes_sorted[index].arrival <= time:
            ready.append(processes_sorted[index])
            index += 1

        if not ready:
            if index < n:
                next_time = processes_sorted[index].arrival
                gantt.append({"pid": "Idle", "start": time, "end": next_time})
                time = next_time
            continue

        p = ready.pop(0)
        run_time = min(quantum, p.remaining)

        start = time
        end = time + run_time
        gantt.append({"pid": p.pid, "start": start, "end": end})

        time = end
        p.remaining -= run_time

        while index < n and processes_sorted[index].arrival <= time:
            ready.append(processes_sorted[index])
            index += 1

        if p.remaining > 0:
            ready.append(p)
        else:
            p.completion = time
            p.turnaround = p.completion - p.arrival
            p.waiting = p.turnaround - p.burst
            finished += 1

    processes.sort(key=lambda p: p.pid)
    return gantt, processes, calculate_cpu_metrics(processes, gantt)


def run_cpu(processes, algorithm, quantum):
    if algorithm == "FCFS":
        return fcfs(processes)
    if algorithm == "SJF":
        return sjf(processes)
    if algorithm == "Round Robin":
        return round_robin(processes, quantum)
    raise ValueError("Unknown CPU algorithm")


def suggest_cpu_algorithm(processes, quantum):
    algorithms = ["FCFS", "SJF", "Round Robin"]
    best_alg = None
    best_score = -10**9
    results = {}

    for alg in algorithms:
        _, _, m = run_cpu(processes, alg, quantum)
        score = -m["avg_waiting"] * 10 - m["avg_turnaround"] * 5 + m["utilization"]
        results[alg] = m

        if score > best_score:
            best_score = score
            best_alg = alg

    return best_alg, results


# =========================
# GUI Application
# =========================

class SimulatorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Dynamic Memory & CPU Scheduling Simulator")
        self.root.geometry("1250x780")
        self.root.configure(bg="#111827")

        self.processes: List[Process] = []
        self.gantt = []
        self.scheduled = []
        self.layout = []
        self.accepted = []
        self.rejected = []
        self.memory_metrics = {}
        self.cpu_metrics = {}
        self.animation_index = 0
        self.animation_running = False

        self.colors = [
            "#60A5FA", "#34D399", "#FBBF24", "#F87171",
            "#A78BFA", "#22D3EE", "#FB923C", "#F472B6"
        ]

        self.create_ui()

    def process_color(self, pid):
        if pid == "Free":
            return "#9CA3AF"
        if pid == "Idle":
            return "#4B5563"
        return self.colors[sum(ord(c) for c in pid) % len(self.colors)]

    def create_ui(self):
        title = tk.Label(
            self.root,
            text="Dynamic Memory Management & CPU Scheduling Simulator",
            bg="#111827",
            fg="white",
            font=("Arial", 20, "bold")
        )
        title.pack(pady=10)

        main = tk.Frame(self.root, bg="#111827")
        main.pack(fill="both", expand=True, padx=15, pady=5)

        left = tk.Frame(main, bg="#1F2937", width=330)
        left.pack(side="left", fill="y", padx=(0, 10))

        right = tk.Frame(main, bg="#111827")
        right.pack(side="right", fill="both", expand=True)

        self.build_input_panel(left)
        self.build_output_panel(right)

    def build_input_panel(self, parent):
        tk.Label(parent, text="Input Panel", bg="#1F2937", fg="white", font=("Arial", 16, "bold")).pack(pady=10)

        form = tk.Frame(parent, bg="#1F2937")
        form.pack(padx=15, pady=5, fill="x")

        self.memory_entry = self.add_entry(form, "Memory Size (KB):", "500")
        self.pid_entry = self.add_entry(form, "Process ID:", "P1")
        self.size_entry = self.add_entry(form, "Process Size:", "100")
        self.arrival_entry = self.add_entry(form, "Arrival Time:", "0")
        self.burst_entry = self.add_entry(form, "Burst Time:", "5")

        tk.Button(
            form,
            text="Add Process",
            command=self.add_process,
            bg="#2563EB",
            fg="white",
            font=("Arial", 11, "bold")
        ).pack(fill="x", pady=8)

        tk.Button(
            form,
            text="Load Example",
            command=self.load_example,
            bg="#7C3AED",
            fg="white",
            font=("Arial", 11, "bold")
        ).pack(fill="x", pady=4)

        tk.Button(
            form,
            text="Clear Processes",
            command=self.clear_processes,
            bg="#DC2626",
            fg="white",
            font=("Arial", 11, "bold")
        ).pack(fill="x", pady=4)

        tk.Label(form, text="Memory Algorithm:", bg="#1F2937", fg="white").pack(anchor="w", pady=(10, 2))
        self.memory_alg = ttk.Combobox(form, values=["First Fit", "Next Fit", "Best Fit", "Worst Fit"], state="readonly")
        self.memory_alg.set("First Fit")
        self.memory_alg.pack(fill="x")

        tk.Label(form, text="CPU Algorithm:", bg="#1F2937", fg="white").pack(anchor="w", pady=(10, 2))
        self.cpu_alg = ttk.Combobox(form, values=["FCFS", "SJF", "Round Robin"], state="readonly")
        self.cpu_alg.set("Round Robin")
        self.cpu_alg.pack(fill="x")

        self.quantum_entry = self.add_entry(form, "Round Robin Quantum:", "2")

        tk.Button(
            form,
            text="Run Simulation",
            command=self.run_simulation,
            bg="#059669",
            fg="white",
            font=("Arial", 12, "bold")
        ).pack(fill="x", pady=12)

        tk.Button(
            form,
            text="Animate Gantt Chart",
            command=self.start_animation,
            bg="#EA580C",
            fg="white",
            font=("Arial", 11, "bold")
        ).pack(fill="x", pady=4)

        self.process_list = tk.Text(parent, height=13, bg="#111827", fg="white", font=("Consolas", 10))
        self.process_list.pack(fill="both", padx=15, pady=10)
        self.update_process_list()

    def add_entry(self, parent, label, default):
        tk.Label(parent, text=label, bg="#1F2937", fg="white").pack(anchor="w", pady=(5, 2))
        entry = tk.Entry(parent)
        entry.insert(0, default)
        entry.pack(fill="x")
        return entry

    def build_output_panel(self, parent):
        top = tk.Frame(parent, bg="#111827")
        top.pack(fill="both", expand=True)

        self.memory_canvas = tk.Canvas(top, bg="#F9FAFB", height=330)
        self.memory_canvas.pack(side="left", fill="both", expand=True, padx=(0, 8))

        self.gantt_canvas = tk.Canvas(top, bg="#F9FAFB", height=330)
        self.gantt_canvas.pack(side="right", fill="both", expand=True, padx=(8, 0))

        bottom = tk.Frame(parent, bg="#111827")
        bottom.pack(fill="both", expand=True, pady=(10, 0))

        self.metrics_text = tk.Text(bottom, bg="#0F172A", fg="white", font=("Consolas", 10))
        self.metrics_text.pack(side="left", fill="both", expand=True, padx=(0, 8))

        self.table_text = tk.Text(bottom, bg="#0F172A", fg="white", font=("Consolas", 10))
        self.table_text.pack(side="right", fill="both", expand=True, padx=(8, 0))

    def add_process(self):
        try:
            p = Process(
                pid=self.pid_entry.get().strip() or f"P{len(self.processes)+1}",
                size=int(self.size_entry.get()),
                arrival=int(self.arrival_entry.get()),
                burst=int(self.burst_entry.get())
            )

            if p.size <= 0 or p.burst <= 0 or p.arrival < 0:
                raise ValueError

            self.processes.append(p)
            self.update_process_list()

            number = len(self.processes) + 1
            self.pid_entry.delete(0, tk.END)
            self.pid_entry.insert(0, f"P{number}")

        except ValueError:
            messagebox.showerror("Invalid Input", "Please enter valid positive numbers.")

    def load_example(self):
        self.processes = [
            Process("P1", 100, 0, 5),
            Process("P2", 200, 1, 3),
            Process("P3", 300, 2, 4),
            Process("P4", 50, 3, 2),
        ]
        self.memory_entry.delete(0, tk.END)
        self.memory_entry.insert(0, "500")
        self.update_process_list()

    def clear_processes(self):
        self.processes = []
        self.update_process_list()
        self.memory_canvas.delete("all")
        self.gantt_canvas.delete("all")
        self.metrics_text.delete("1.0", tk.END)
        self.table_text.delete("1.0", tk.END)

    def update_process_list(self):
        self.process_list.delete("1.0", tk.END)
        self.process_list.insert(tk.END, "Current Processes:\n")
        self.process_list.insert(tk.END, "-" * 35 + "\n")
        self.process_list.insert(tk.END, f"{'PID':<6}{'Size':<8}{'Arr':<8}{'Burst':<8}\n")
        for p in self.processes:
            self.process_list.insert(tk.END, f"{p.pid:<6}{p.size:<8}{p.arrival:<8}{p.burst:<8}\n")

    def run_simulation(self):
        if not self.processes:
            messagebox.showwarning("No Processes", "Add at least one process first.")
            return

        try:
            memory_size = int(self.memory_entry.get())
            quantum = int(self.quantum_entry.get())

            if memory_size <= 0 or quantum <= 0:
                raise ValueError

        except ValueError:
            messagebox.showerror("Invalid Input", "Memory size and quantum must be positive numbers.")
            return

        self.layout, self.accepted, self.rejected, self.memory_metrics = allocate_memory(
            self.processes,
            memory_size,
            self.memory_alg.get()
        )

        if not self.accepted:
            messagebox.showwarning("No Accepted Processes", "No process fits in memory. CPU scheduling cannot run.")
            self.draw_memory(memory_size)
            return

        self.gantt, self.scheduled, self.cpu_metrics = run_cpu(
            self.accepted,
            self.cpu_alg.get(),
            quantum
        )

        self.memory_best, self.memory_results = suggest_memory_algorithm(self.processes, memory_size)
        self.cpu_best, self.cpu_results = suggest_cpu_algorithm(self.accepted, quantum)

        self.draw_memory(memory_size)
        self.draw_gantt(full=True)
        self.show_metrics()
        self.show_process_table()

    def draw_memory(self, memory_size):
        c = self.memory_canvas
        c.delete("all")

        width = c.winfo_width() or 500
        height = c.winfo_height() or 330

        c.create_text(width // 2, 25, text="Memory Visualization", font=("Arial", 16, "bold"), fill="#111827")

        x = 80
        y = 55
        block_w = width - 160
        block_h_total = height - 100

        c.create_rectangle(x, y, x + block_w, y + block_h_total, outline="#111827", width=2)

        for block in self.layout:
            block_h = (block["size"] / memory_size) * block_h_total
            block_y = y + (block["start"] / memory_size) * block_h_total

            color = self.process_color(block["pid"])
            c.create_rectangle(x, block_y, x + block_w, block_y + block_h, fill=color, outline="#111827", width=2)

            label = f'{block["pid"]} - {block["size"]} KB'
            if block_h > 20:
                c.create_text(x + block_w / 2, block_y + block_h / 2, text=label, font=("Arial", 10, "bold"))

        c.create_text(
            width // 2,
            height - 25,
            text=f"Used: {self.memory_metrics['used']} KB | Free: {self.memory_metrics['free']} KB | Utilization: {self.memory_metrics['utilization']:.2f}% | Fragmentation: {self.memory_metrics['fragmentation']} KB",
            font=("Arial", 10),
            fill="#111827"
        )

    def draw_gantt(self, full=False):
        c = self.gantt_canvas
        c.delete("all")

        width = c.winfo_width() or 500
        height = c.winfo_height() or 330

        c.create_text(width // 2, 25, text="CPU Scheduling Gantt Chart", font=("Arial", 16, "bold"), fill="#111827")

        if not self.gantt:
            return

        if full:
            blocks = self.gantt
        else:
            blocks = self.gantt[:self.animation_index]

        total_time = max(g["end"] for g in self.gantt)
        x = 50
        y = 120
        gantt_w = width - 100
        gantt_h = 70

        current_time = blocks[-1]["end"] if blocks else 0
        running = blocks[-1]["pid"] if blocks else "None"

        c.create_text(width // 2, 65, text=f"Running Process: {running}     Current Time: {current_time}", font=("Arial", 12, "bold"))

        queue = []
        for p in self.scheduled:
            done = p.completion <= current_time and p.completion != 0
            arrived = p.arrival <= current_time
            if arrived and not done and p.pid != running:
                queue.append(p.pid)

        c.create_text(width // 2, 90, text=f"Ready Queue: {'  '.join(queue) if queue else 'Empty'}", font=("Arial", 11))

        for g in blocks:
            bx = x + (g["start"] / total_time) * gantt_w
            bw = ((g["end"] - g["start"]) / total_time) * gantt_w

            c.create_rectangle(bx, y, bx + bw, y + gantt_h, fill=self.process_color(g["pid"]), outline="#111827", width=2)
            c.create_text(bx + bw / 2, y + gantt_h / 2, text=g["pid"], font=("Arial", 11, "bold"))
            c.create_text(bx, y + gantt_h + 18, text=str(g["start"]), font=("Arial", 9))

        if blocks:
            last_x = x + (blocks[-1]["end"] / total_time) * gantt_w
            c.create_text(last_x, y + gantt_h + 18, text=str(blocks[-1]["end"]), font=("Arial", 9))

    def start_animation(self):
        if not self.gantt:
            messagebox.showwarning("Run First", "Run the simulation first.")
            return

        self.animation_index = 0
        self.animation_running = True
        self.animate_step()

    def animate_step(self):
        if not self.animation_running:
            return

        if self.animation_index <= len(self.gantt):
            self.draw_gantt(full=False)
            self.animation_index += 1
            self.root.after(800, self.animate_step)
        else:
            self.animation_running = False

    def show_metrics(self):
        self.metrics_text.delete("1.0", tk.END)

        self.metrics_text.insert(tk.END, "MEMORY METRICS\n")
        self.metrics_text.insert(tk.END, "=" * 45 + "\n")
        self.metrics_text.insert(tk.END, f"Memory Algorithm: {self.memory_alg.get()}\n")
        self.metrics_text.insert(tk.END, f"Used Memory: {self.memory_metrics['used']} KB\n")
        self.metrics_text.insert(tk.END, f"Free Memory: {self.memory_metrics['free']} KB\n")
        self.metrics_text.insert(tk.END, f"Memory Utilization: {self.memory_metrics['utilization']:.2f}%\n")
        self.metrics_text.insert(tk.END, f"External Fragmentation: {self.memory_metrics['fragmentation']} KB\n")
        self.metrics_text.insert(tk.END, f"Accepted Processes: {', '.join(p.pid for p in self.accepted) if self.accepted else 'None'}\n")
        self.metrics_text.insert(tk.END, f"Rejected Processes: {', '.join(p.pid for p in self.rejected) if self.rejected else 'None'}\n\n")

        self.metrics_text.insert(tk.END, "CPU METRICS\n")
        self.metrics_text.insert(tk.END, "=" * 45 + "\n")
        self.metrics_text.insert(tk.END, f"CPU Algorithm: {self.cpu_alg.get()}\n")
        self.metrics_text.insert(tk.END, f"Average Waiting Time: {self.cpu_metrics['avg_waiting']:.2f}\n")
        self.metrics_text.insert(tk.END, f"Average Turnaround Time: {self.cpu_metrics['avg_turnaround']:.2f}\n")
        self.metrics_text.insert(tk.END, f"CPU Utilization: {self.cpu_metrics['utilization']:.2f}%\n\n")

        self.metrics_text.insert(tk.END, "AI SUGGESTION\n")
        self.metrics_text.insert(tk.END, "=" * 45 + "\n")
        self.metrics_text.insert(tk.END, f"Best Memory Algorithm: {self.memory_best}\n")
        self.metrics_text.insert(tk.END, "Reason: Highest memory efficiency with low fragmentation.\n\n")
        self.metrics_text.insert(tk.END, f"Best CPU Algorithm: {self.cpu_best}\n")
        self.metrics_text.insert(tk.END, "Reason: Lowest waiting and turnaround time with good utilization.\n")

    def show_process_table(self):
        self.table_text.delete("1.0", tk.END)

        self.table_text.insert(tk.END, "PROCESS SCHEDULING TABLE\n")
        self.table_text.insert(tk.END, "=" * 65 + "\n")
        self.table_text.insert(tk.END, f"{'PID':<8}{'Arrival':<10}{'Burst':<10}{'Completion':<13}{'Waiting':<10}{'Turnaround':<12}\n")
        self.table_text.insert(tk.END, "-" * 65 + "\n")

        for p in self.scheduled:
            self.table_text.insert(
                tk.END,
                f"{p.pid:<8}{p.arrival:<10}{p.burst:<10}{p.completion:<13}{p.waiting:<10}{p.turnaround:<12}\n"
            )

        self.table_text.insert(tk.END, "\nGANTT CHART BLOCKS\n")
        self.table_text.insert(tk.END, "=" * 65 + "\n")

        for g in self.gantt:
            self.table_text.insert(tk.END, f"{g['pid']} runs from {g['start']} to {g['end']}\n")


if __name__ == "__main__":
    root = tk.Tk()
    app = SimulatorApp(root)
    root.mainloop()
