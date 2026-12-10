import { CommonModule } from '@angular/common';
import { Component, ElementRef, OnDestroy, OnInit, ViewChild, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import * as d3 from 'd3';
import { EvaluationService } from './evaluation.service';
import { CoreTask, Measure, Task, Team } from './models';

interface WheelDatum {
  name: string;
  title: string;
  id: string;
  type: 'root' | 'core' | 'task' | 'measure';
  children?: WheelDatum[];
}

interface Arc { x0: number; x1: number; y0: number; y1: number; }
type WheelNode = d3.HierarchyRectangularNode<WheelDatum> & { current: Arc; target: Arc };

// Same look and behavior as the Flask Task Wheel (static/js/app.js): two rings at a time,
// click a segment to zoom in, click the center to zoom out.
const RINGS = 2;
const PARENT_COLORS: Record<string, string> = { core: '#1f5fa8', task: '#4f8fd6' };
const RATING_COLORS: Record<string, string> = { GREEN: '#22c55e', YELLOW: '#facc15', RED: '#ef4444' };
const NOT_ASSESSED = '#cbd5e1';

@Component({
  selector: 'app-wheel',
  standalone: true,
  imports: [CommonModule],
  template: `
<section class="page-heading">
  <div>
    <span class="eyebrow">ASSESSMENT OVERVIEW</span>
    <h1>Core Task Wheel</h1>
    <p>Click a segment to zoom in. Click the center to zoom out. Click a measure to open its assessment.</p>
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
      <button class="button outline" (click)="back()" [disabled]="!zoomed()">← Back</button>
      <button class="button outline" (click)="reset()" [disabled]="!zoomed()">Reset view</button>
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
    <p><span class="swatch" style="background:#1f5fa8"></span> Core task · <span class="swatch" style="background:#4f8fd6;margin-left:6px"></span> Task</p>
    <div class="guidance">
      <strong>Details</strong>
      <p>{{ selectedInfo() }}</p>
    </div>
  </aside>
</div>
`,
})
export class WheelComponent implements OnInit, OnDestroy {
  readonly api = inject(EvaluationService);
  private readonly router = inject(Router);

  readonly currentName = signal('Exercise');
  readonly selectedInfo = signal('Hover a segment for details.');
  readonly selectedTeamId = signal('');
  readonly zoomed = signal(false);
  readonly activePlayCard = computed(() => this.api.playCards().find(card => card.day === this.api.exercise().currentDay));
  readonly rootData = computed<WheelDatum>(() => ({
    name: this.api.exercise().name || 'Exercise',
    title: 'All core tasks',
    id: 'root',
    type: 'root',
    children: this.api.coreTasks().map((coreTask: CoreTask) => ({
      id: coreTask.id,
      name: coreTask.name,
      title: coreTask.name,
      type: 'core' as const,
      children: coreTask.tasks.map((task: Task) => ({
        id: task.id,
        name: task.code,
        title: task.title,
        type: 'task' as const,
        children: this.api.measures()
          .filter((measure: Measure) => measure.taskId === task.id)
          .map((measure: Measure) => ({ id: measure.id, name: measure.code, title: measure.title, type: 'measure' as const })),
      })),
    })),
  }));

  private chartEl?: HTMLDivElement;
  private root?: WheelNode;
  private focus?: WheelNode;
  private focusId = 'root';
  private width = 0;
  private zoomTo?: (p: WheelNode, animate?: boolean) => void;
  private recolor?: () => void;
  private resize?: ResizeObserver;
  private timer?: d3.Timer;

  // The chart div sits inside *ngIf, so it appears only after the catalog loads. Draw as soon as it exists.
  @ViewChild('chart') set chart(ref: ElementRef<HTMLDivElement> | undefined) {
    if (ref?.nativeElement === this.chartEl) return;
    this.resize?.disconnect();
    this.chartEl = ref?.nativeElement;
    if (!this.chartEl) return;
    if (!this.selectedTeamId()) this.selectedTeamId.set(this.api.teams()[0]?.id || '');
    this.draw();
    if (typeof ResizeObserver !== 'undefined') {
      this.resize = new ResizeObserver(() => {
        if (this.chartEl && Math.abs(this.chartEl.clientWidth - this.width) > 4) this.draw();
      });
      this.resize.observe(this.chartEl);
    }
  }

  async ngOnInit() {
    if (!this.api.teams().length && !this.api.loading()) {
      await this.api.loadCatalog();
    }
  }

  ngOnDestroy() {
    this.resize?.disconnect();
    this.timer?.stop();
  }

  reset() {
    if (this.root) this.zoomTo?.(this.root);
  }

  back() {
    if (this.focus?.parent) this.zoomTo?.(this.focus.parent as WheelNode);
  }

  changeTeam(teamId: string) {
    this.selectedTeamId.set(teamId);
    this.selectedInfo.set(`Showing saved evaluation status for ${this.teamName(teamId)}.`);
    this.recolor?.();
  }

  private teamName(teamId: string): string {
    return this.api.teams().find((team: Team) => team.id === teamId)?.name || 'selected team';
  }

  private rating(measureId: string): string | undefined {
    // Prefer today's play card, then fall back to the general (no play card) evaluation.
    const day = this.api.exercise().currentDay;
    const playCardId = this.activePlayCard()?.id;
    const evaluation = (playCardId && this.api.find(this.selectedTeamId(), measureId, playCardId, day))
      || this.api.find(this.selectedTeamId(), measureId, 'general', day);
    return evaluation?.rating;
  }

  private fill(d: WheelNode): string {
    if (d.data.type !== 'measure') return PARENT_COLORS[d.data.type];
    return RATING_COLORS[this.rating(d.data.id) || ''] || NOT_ASSESSED;
  }

  private describe(d: WheelNode): string {
    if (d.data.type === 'measure') {
      const rating = this.rating(d.data.id)?.replace('_', ' ').toLowerCase() || 'not assessed';
      return `${d.data.name}: ${d.data.title}. Status for ${this.teamName(this.selectedTeamId())}: ${rating}. Click to evaluate.`;
    }
    const count = d.leaves().filter(l => l.data.type === 'measure').length;
    const what = d.data.type === 'core' ? `${d.children?.length || 0} tasks, ${count} measures` : `${count} measures`;
    return `${d.data.name}${d.data.title !== d.data.name ? `: ${d.data.title}` : ''} (${what}). Click to zoom in.`;
  }

  draw() {
    const el = this.chartEl;
    if (!el || !this.api.coreTasks().length) return;
    el.replaceChildren();
    const top = el.getBoundingClientRect().top + window.scrollY;
    const fitHeight = window.innerHeight - top - 24;
    this.width = el.clientWidth;
    const size = Math.max(320, Math.min(el.clientWidth || 700, 760, fitHeight));
    const radius = size / ((RINGS + 1) * 2);

    const root = d3.hierarchy<WheelDatum>(this.rootData()).count() as unknown as WheelNode;
    d3.partition<WheelDatum>().size([2 * Math.PI, root.height + 1])(root as d3.HierarchyNode<WheelDatum>);
    root.each(d => ((d as WheelNode).current = { x0: d.x0, x1: d.x1, y0: d.y0, y1: d.y1 }));
    this.root = root;

    const arc = d3.arc<Arc>()
      .startAngle(d => d.x0).endAngle(d => d.x1)
      .padAngle(d => Math.min((d.x1 - d.x0) / 2, 0.005)).padRadius(radius * 1.5)
      .innerRadius(d => d.y0 * radius).outerRadius(d => Math.max(d.y0 * radius, d.y1 * radius - 1));
    const visible = (d: Arc) => d.y1 <= RINGS + 1 && d.y0 >= 1 && d.x1 > d.x0;
    // Show a label only when its arc is long enough to hold the text.
    const labelVisible = (d: Arc, _text: string) => visible(d) && (d.x1 - d.x0) * ((d.y0 + d.y1) / 2) * radius > 15;
    const labelTransform = (d: Arc) => {
      const x = ((d.x0 + d.x1) / 2) * 180 / Math.PI;
      const y = ((d.y0 + d.y1) / 2) * radius;
      return `rotate(${x - 90}) translate(${y},0) rotate(${x < 180 ? 0 : 180})`;
    };
    // Use the full name when it fits across the ring (shrinking the font a little if needed),
    // else a short form ("Core Task 2" -> "CT 2"), else trim it.
    const svgEl = d3.select(el).append('svg').attr('width', 0).attr('height', 0).style('position', 'absolute')
      .style('font', '12px Inter, system-ui, sans-serif');
    const probe = svgEl.append('text');
    const widths = new Map<string, number>();
    const measure = (text: string, px: number, weight: number) => {
      const key = `${px}|${weight}|${text}`;
      if (!widths.has(key)) {
        probe.attr('font-size', `${px}px`).attr('font-weight', weight).text(text);
        widths.set(key, (probe.node() as SVGTextElement).getComputedTextLength());
      }
      return widths.get(key)!;
    };
    const fits = (d: WheelNode, text: string, px = 12) => measure(text, px, d.data.type === 'core' ? 700 : 500) <= radius - 12;
    const fontSize = (d: WheelNode) => (fits(d, d.data.name) || !fits(d, d.data.name, 10) ? 12 : 10);
    const labelText = (d: WheelNode) => {
      const name = d.data.name;
      if (fits(d, name, fontSize(d))) return name;
      const short = name.replace(/^core task\s*/i, 'CT ');
      if (fits(d, short)) return short;
      let cut = short;
      while (cut.length > 3 && !fits(d, `${cut}…`)) cut = cut.slice(0, -1);
      return `${cut}…`;
    };
    const opacity = (d: WheelNode, a: Arc) => (visible(a) ? (d.children ? 1 : 0.9) : 0);

    const svg = d3.select(el).append('svg')
      .attr('viewBox', `${-size / 2} ${-size / 2} ${size} ${size}`).attr('width', size).attr('height', size)
      .attr('aria-label', 'Assessment wheel').style('font', '12px Inter, system-ui, sans-serif');
    const g = svg.append('g');
    const nodes = root.descendants().slice(1) as WheelNode[];

    const path = g.selectAll<SVGPathElement, WheelNode>('path').data(nodes).join('path')
      .attr('fill', d => this.fill(d))
      .attr('fill-opacity', d => opacity(d, d.current))
      .attr('stroke-opacity', d => +visible(d.current))
      .attr('pointer-events', d => (visible(d.current) ? 'auto' : 'none'))
      .style('stroke', 'var(--wheel-gap,#fff)').attr('stroke-width', 1.5)
      .style('cursor', 'pointer')
      .attr('d', d => arc(d.current))
      .on('mouseover', (_, d) => this.selectedInfo.set(this.describe(d)))
      .on('click', (_, d) => {
        if (d.data.type === 'measure') {
          this.router.navigate(['/assess'], { queryParams: { measure: d.data.id, team: this.selectedTeamId() } });
        } else if (d.children) {
          zoom(d);
        }
      });
    const titles = path.append('title').text(d => this.describe(d));

    const label = g.append('g').attr('pointer-events', 'none').attr('text-anchor', 'middle')
      .selectAll<SVGTextElement, WheelNode>('text').data(nodes).join('text')
      .attr('dy', '0.35em')
      .attr('fill', d => (d.data.type === 'measure' ? '#10213d' : '#ffffff'))
      .attr('font-weight', d => (d.data.type === 'core' ? 700 : 500))
      .attr('font-size', d => `${fontSize(d)}px`)
      .attr('fill-opacity', d => +labelVisible(d.current, labelText(d)))
      .attr('transform', d => labelTransform(d.current))
      .text(labelText);

    const center = svg.append('circle').attr('r', radius - 2)
      .style('fill', 'var(--wheel-center,#10234b)').style('cursor', 'pointer')
      .on('click', () => this.back());
    center.append('title').text('Click to zoom out');
    const centerText = svg.append('text').attr('text-anchor', 'middle').attr('pointer-events', 'none')
      .style('fill', '#ffffff');
    const setCenter = (p: WheelNode) => {
      centerText.selectAll('tspan').remove();
      centerText.append('tspan').attr('x', 0).attr('dy', p.parent ? '-0.3em' : '0.35em')
        .style('font-weight', 700).style('font-size', '15px')
        .text(p.data.name.length > 18 ? `${p.data.name.slice(0, 17)}…` : p.data.name);
      if (p.parent) {
        centerText.append('tspan').attr('x', 0).attr('dy', '1.5em').style('font-size', '11px').style('opacity', 0.8)
          .text('↑ click to zoom out');
      }
    };

    const zoom = (p: WheelNode, animate = true) => {
      this.focus = p;
      this.focusId = p.data.id;
      this.zoomed.set(!!p.parent);
      this.currentName.set(p.data.name);
      setCenter(p);
      root.each(n => {
        const d = n as WheelNode;
        d.target = {
          x0: Math.max(0, Math.min(1, (d.x0 - p.x0) / (p.x1 - p.x0))) * 2 * Math.PI,
          x1: Math.max(0, Math.min(1, (d.x1 - p.x0) / (p.x1 - p.x0))) * 2 * Math.PI,
          y0: Math.max(0, d.y0 - p.depth),
          y1: Math.max(0, d.y1 - p.depth),
        };
      });
      const render = (labels: boolean) => {
        path.attr('d', d => arc(d.current));
        if (labels) label.attr('transform', d => labelTransform(d.current));
      };
      const settle = () => {
        nodes.forEach(d => (d.current = d.target));
        path.attr('fill-opacity', d => opacity(d, d.current)).attr('stroke-opacity', d => +visible(d.current))
          .attr('pointer-events', d => (visible(d.current) ? 'auto' : 'none'));
        label.attr('fill-opacity', d => +labelVisible(d.current, labelText(d)));
        render(true);
      };
      this.timer?.stop();
      if (!animate) {
        settle();
        return;
      }
      // Animate with a plain d3 timer. selection.transition() is missing from the Angular build of d3.
      const from = new Map(nodes.map(d => [d, d3.interpolate(d.current, d.target)]));
      label.attr('fill-opacity', 0);
      path.attr('pointer-events', 'none')
        .attr('fill-opacity', d => (visible(d.current) || visible(d.target) ? (d.children ? 1 : 0.9) : 0));
      this.timer = d3.timer(elapsed => {
        const k = d3.easeCubicInOut(Math.min(1, elapsed / 650));
        nodes.forEach(d => (d.current = from.get(d)!(k)));
        render(false);
        if (k >= 1) {
          this.timer?.stop();
          settle();
        }
      });
    };
    this.zoomTo = zoom;
    this.recolor = () => {
      path.attr('fill', d => this.fill(d));
      titles.text(d => this.describe(d));
    };

    // Keep the zoom level across redraws (window resize).
    const keep = (root.descendants() as WheelNode[]).find(d => d.data.id === this.focusId) || root;
    zoom(keep, false);
  }
}
