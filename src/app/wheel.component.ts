import { CommonModule } from '@angular/common';
import { AfterViewInit, Component, ElementRef, OnDestroy, ViewChild, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import * as d3 from 'd3';
import { EvaluationService } from './evaluation.service';
import { CoreTask, Measure, Task, Team } from './models';

interface WheelDatum {
  name: string;
  id: string;
  type: 'root' | 'core' | 'task' | 'measure';
  children?: WheelDatum[];
  value?: number;
}

@Component({
  selector: 'app-wheel',
  standalone: true,
  imports: [CommonModule],
  template: `
<section class="page-heading">
  <div>
    <span class="eyebrow">ASSESSMENT OVERVIEW</span>
    <h1>Core Task Wheel</h1>
    <p>Live task hierarchy with evaluation status by team. Click a measure to open its assessment.</p>
  </div>
  <span class="tag">{{ api.loading() ? 'Loading…' : 'Live API' }}</span>
</section>

<div class="panel empty" *ngIf="api.loading()">Loading assessment wheel…</div>
<div class="panel empty" *ngIf="!api.loading() && api.loadError()">{{ api.loadError() }}</div>

<div class="wheel-layout" *ngIf="!api.loading() && !api.loadError()">
  <section class="panel chart-panel">
    <div #chart class="chart" role="img" aria-label="Interactive hierarchical assessment wheel"></div>
  </section>
  <aside class="panel legend">
    <div class="wheel-toolbar">
      <button class="button outline" (click)="back()" [disabled]="path().length===1">← Back</button>
      <button class="button outline" (click)="reset()" [disabled]="path().length===1">Reset view</button>
    </div>
    <p class="muted">Viewing: <strong>{{ currentName() }}</strong></p>
    <label class="team-pick">
      Team
      <select [value]="selectedTeamId()" (change)="changeTeam($any($event.target).value)">
        <option *ngFor="let team of api.teams()" [value]="team.id">{{ team.name }}</option>
      </select>
    </label>
    <h2>Status legend</h2>
    <p><span class="swatch" style="background:#22c55e"></span> Green — complete</p>
    <p><span class="swatch" style="background:#facc15"></span> Yellow — partial</p>
    <p><span class="swatch" style="background:#ef4444"></span> Red — needs improvement</p>
    <p><span class="swatch" style="background:#cbd5e1"></span> Not assessed</p>
    <p>Measure colors now reflect the saved evaluation for the selected team and current play card/day when available.</p>
    <div class="guidance">
      <strong>Selected</strong>
      <p>{{ selectedInfo() }}</p>
    </div>
  </aside>
</div>
`,
})
export class WheelComponent implements AfterViewInit, OnDestroy {
  readonly api = inject(EvaluationService);
  private readonly router = inject(Router);

  @ViewChild('chart') chart!: ElementRef<HTMLDivElement>;

  readonly currentName = signal('Exercise');
  readonly selectedInfo = signal('Click a segment to explore.');
  readonly selectedTeamId = signal('');
  readonly activePlayCard = computed(() => this.api.playCards().find(card => card.day === this.api.exercise().currentDay));
  readonly root = computed<WheelDatum>(() => ({
    name: this.api.exercise().name || 'Exercise',
    id: 'root',
    type: 'root',
    children: this.api.coreTasks().map((coreTask: CoreTask) => ({
      id: coreTask.id,
      name: coreTask.name,
      type: 'core' as const,
      children: coreTask.tasks.map((task: Task) => ({
        id: task.id,
        name: task.code,
        type: 'task' as const,
        children: this.api.measures()
          .filter((measure: Measure) => measure.taskId === task.id)
          .map((measure: Measure) => ({ id: measure.id, name: measure.code, type: 'measure' as const, value: 1 })),
      })),
    })),
  }));
  readonly path = signal<WheelDatum[]>([]);

  private resize?: ResizeObserver;
  private readonly onResize = () => this.draw();

  async ngAfterViewInit() {
    if (!this.api.teams().length && !this.api.loading()) {
      await this.api.loadCatalog();
    }
    if (!this.api.loadError()) {
      this.selectedTeamId.set(this.api.teams()[0]?.id || '');
      this.reset();
      this.draw();
      window.addEventListener('resize', this.onResize);
      if (typeof ResizeObserver !== 'undefined') {
        this.resize = new ResizeObserver(() => this.draw());
        this.resize.observe(this.chart.nativeElement);
      }
    }
  }

  ngOnDestroy() {
    this.resize?.disconnect();
    window.removeEventListener('resize', this.onResize);
  }

  reset() {
    this.path.set([this.root()]);
    this.update();
  }

  back() {
    if (this.path().length > 1) {
      this.path.update(items => items.slice(0, -1));
      this.update();
    }
  }

  changeTeam(teamId: string) {
    this.selectedTeamId.set(teamId);
    this.selectedInfo.set(`Showing saved evaluation status for ${this.teamName(teamId)}.`);
    this.draw();
  }

  private update() {
    this.currentName.set(this.path()[this.path().length - 1]?.name || this.root().name);
    this.draw();
  }

  private enter(d: WheelDatum) {
    if (d === this.path()[this.path().length - 1]) {
      this.back();
      return;
    }
    if (d.type === 'measure') {
      this.router.navigate(['/assess'], { queryParams: { measure: d.id, team: this.selectedTeamId() } });
      return;
    }
    this.path.update(items => [...items, d]);
    this.selectedInfo.set(`${d.name} selected. Use Back to return.`);
    this.update();
  }

  private teamName(teamId: string): string {
    return this.api.teams().find((team: Team) => team.id === teamId)?.name || 'selected team';
  }

  private measureColor(measureId: string): string {
    const playCardId = this.activePlayCard()?.id || 'general';
    const evaluation = this.api.find(this.selectedTeamId(), measureId, playCardId, this.api.exercise().currentDay);
    switch (evaluation?.rating) {
      case 'GREEN':
        return '#22c55e';
      case 'YELLOW':
        return '#facc15';
      case 'RED':
        return '#ef4444';
      default:
        return '#cbd5e1';
    }
  }

  draw() {
    if (!this.chart || !this.path().length) return;
    const el = this.chart.nativeElement;
    el.replaceChildren();
    const top = el.getBoundingClientRect().top + window.scrollY;
    const fitHeight = window.innerHeight - top - 24;
    const size = Math.max(280, Math.min(el.clientWidth || 700, 760, fitHeight));
    const radius = size / 2 - 18;
    const root = d3.hierarchy<WheelDatum>(this.path()[this.path().length - 1]).sum(d => d.value || 0) as d3.HierarchyRectangularNode<WheelDatum>;
    d3.partition<WheelDatum>().size([2 * Math.PI, radius])(root);
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${size} ${size}`).attr('width', size).attr('height', size).attr('aria-label', 'Assessment wheel');
    const g = svg.append('g').attr('transform', `translate(${size / 2},${size / 2})`);
    const arc = d3.arc<d3.HierarchyRectangularNode<WheelDatum>>().startAngle(d => d.x0).endAngle(d => d.x1).padAngle(0.008).padRadius(radius / 2)
      .innerRadius(d => d.y0 === 0 ? 0 : d.y0 * 0.90).outerRadius(d => Math.max(d.y0 * 0.90 + 1, d.y1 * 0.90 - 2));
    const colors: Record<string, string> = { root: '#10234b', core: '#50b8d6', task: '#94a3b8', measure: '#cbd5e1' };
    const nodes = g.selectAll<SVGPathElement, d3.HierarchyRectangularNode<WheelDatum>>('path').data(root.descendants()).join('path')
      .attr('d', arc)
      .attr('fill', d => d.data.type === 'measure' ? this.measureColor(d.data.id) : colors[d.data.type])
      .style('stroke', 'var(--wheel-gap,#fff)')
      .attr('stroke-width', 1.5)
      .style('cursor', 'pointer')
      .on('click', (_, d) => this.enter(d.data));
    nodes.append('title').text(d => {
      if (d.data.type === 'measure') {
        const playCardId = this.activePlayCard()?.id || 'general';
        const evaluation = this.api.find(this.selectedTeamId(), d.data.id, playCardId, this.api.exercise().currentDay);
        const rating = evaluation?.rating?.replace('_', ' ').toLowerCase() || 'not assessed';
        return `${d.data.name} — ${rating} for ${this.teamName(this.selectedTeamId())}. Click to evaluate.`;
      }
      return `${d.data.name} — click to ${d.depth === 0 ? (this.path().length > 1 ? 'go up one level' : 'stay on the full wheel') : 'zoom'}`;
    });
    g.selectAll<SVGTextElement, d3.HierarchyRectangularNode<WheelDatum>>('text.segment').data(root.descendants().filter(d => d.depth > 0 && d.x1 - d.x0 > 0.20))
      .join('text').attr('class', 'segment').attr('pointer-events', 'none').attr('text-anchor', 'middle').attr('font-size', 12).attr('fill', '#10213d')
      .attr('transform', d => {
        const a = (d.x0 + d.x1) / 2 - Math.PI / 2;
        const r = (d.y0 + d.y1) * 0.45;
        return `translate(${Math.cos(a) * r},${Math.sin(a) * r}) rotate(${(a * 180 / Math.PI) + 90})`;
      })
      .text(d => d.data.name.length > 15 ? `${d.data.name.slice(0, 13)}…` : d.data.name);
  }
}
