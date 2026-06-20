import { Component, ElementRef, ViewChild, AfterViewChecked, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ChatService, UserLocation } from '../../services/chat.service';

@Component({
  selector: 'app-chat',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './chat.component.html',
  styleUrls: ['./chat.component.css'],
})
export class ChatComponent implements AfterViewChecked {
  protected readonly chat = inject(ChatService);

  protected input = '';
  protected useMyLocation = signal<boolean>(false);
  protected userLocation = signal<UserLocation | null>(null);
  protected errorMsg = signal<string | null>(null);

  @ViewChild('scrollAnchor') scrollAnchor?: ElementRef<HTMLDivElement>;
  private shouldScroll = false;

  ngAfterViewChecked(): void {
    if (this.shouldScroll && this.scrollAnchor) {
      this.scrollAnchor.nativeElement.scrollIntoView({ behavior: 'smooth' });
      this.shouldScroll = false;
    }
  }

  protected toggleLocation(): void {
    const next = !this.useMyLocation();
    this.useMyLocation.set(next);
    if (next && !this.userLocation()) {
      this.requestGeolocation();
    }
  }

  private requestGeolocation(): void {
    if (!('geolocation' in navigator)) {
      this.errorMsg.set('Browser does not support geolocation.');
      this.useMyLocation.set(false);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        this.userLocation.set({ lat: pos.coords.latitude, lng: pos.coords.longitude });
        this.errorMsg.set(null);
      },
      (err) => {
        this.errorMsg.set(`Failed to get location: ${err.message}`);
        this.useMyLocation.set(false);
      },
      { enableHighAccuracy: false, timeout: 8000, maximumAge: 60_000 },
    );
  }

  protected async send(): Promise<void> {
    const text = this.input.trim();
    if (!text || this.chat.loading()) return;

    this.chat.appendUser(text);
    this.input = '';
    this.shouldScroll = true;
    this.chat.loading.set(true);
    this.errorMsg.set(null);

    const loc = this.useMyLocation() ? this.userLocation() ?? undefined : undefined;

    this.chat.send(text, loc).subscribe({
      next: (res) => {
        this.chat.appendAssistant(res.reply);
        this.chat.setPlaces(res.places, res.map_center);
        this.chat.loading.set(false);
        this.shouldScroll = true;
      },
      error: (err) => {
        const detail = err?.error?.detail || err?.message || 'Unknown error';
        this.chat.appendAssistant(`⚠️ An error occurred: ${detail}`);
        this.chat.loading.set(false);
        this.shouldScroll = true;
      },
    });
  }

  protected onEnter(event: KeyboardEvent): void {
    if (!event.shiftKey) {
      event.preventDefault();
      void this.send();
    }
  }

  protected focusPlace(placeId: string): void {
    this.chat.selectPlace(placeId);
  }
}
