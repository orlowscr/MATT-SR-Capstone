import { Component, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root', standalone: true,
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  template: `
    <header class="topbar"><a class="brand" routerLink="/">MATT <small>Assessor Prototype</small></a>
      <nav aria-label="Main navigation">
        <a routerLink="/" routerLinkActive="active" [routerLinkActiveOptions]="{exact:true}">Home</a>
        <a routerLink="/assess" routerLinkActive="active">Evaluations</a>
        <a routerLink="/wheel" routerLinkActive="active">Assessment Wheel</a>
      </nav>
      <span class="event-pill">Demo Event · Day 2</span>
      <button type="button" class="theme-toggle" (click)="toggleTheme()" [attr.aria-pressed]="dark()">{{ dark() ? 'Light mode' : 'Dark mode' }}</button>
    </header>
    <main class="container"><router-outlet /></main>
    <footer>Training prototype · Approved sample data only · No authentication or backend connected</footer>
  `
})
export class AppComponent {
  // The theme is applied in index.html before Angular loads, so we read it back here.
  readonly dark = signal(document.documentElement.getAttribute('data-theme') === 'dark');

  toggleTheme() {
    const next = this.dark() ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    try { localStorage.setItem('matt-theme', next); } catch { /* storage blocked: still switch for this page */ }
    this.dark.set(next === 'dark');
  }
}
