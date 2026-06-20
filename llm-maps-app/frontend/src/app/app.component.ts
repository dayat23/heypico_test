import { Component } from '@angular/core';
import { ChatComponent } from './components/chat/chat.component';
import { MapComponent } from './components/map/map.component';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [ChatComponent, MapComponent],
  template: `
    <div class="layout">
      <aside class="chat-side">
        <app-chat />
      </aside>
      <main class="map-side">
        <app-map />
      </main>
    </div>
  `,
  styles: [`
    .layout {
      display: grid;
      grid-template-columns: minmax(360px, 480px) 1fr;
      height: 100vh;
      width: 100vw;
    }
    .chat-side {
      height: 100%;
      min-height: 0;
    }
    .map-side {
      height: 100%;
      min-height: 0;
    }
    @media (max-width: 768px) {
      .layout {
        grid-template-columns: 1fr;
        grid-template-rows: 50vh 50vh;
      }
    }
  `],
})
export class AppComponent {}
