import { Injectable, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../environments/environment';

export type ChatRole = 'user' | 'assistant';

export interface ChatMessage {
  role: ChatRole;
  content: string;
}

export interface UserLocation {
  lat: number;
  lng: number;
}

export interface Place {
  place_id: string;
  name: string;
  address?: string;
  lat: number;
  lng: number;
  rating?: number;
  user_ratings_total?: number;
  types: string[];
  directions_url: string;
  place_url: string;
}

export interface ChatResponse {
  reply: string;
  places: Place[];
  map_center: UserLocation | null;
}

interface ChatRequest {
  message: string;
  history: ChatMessage[];
  user_location?: UserLocation;
}

@Injectable({ providedIn: 'root' })
export class ChatService {
  // Shared reactive state — both Chat and Map components subscribe to these.
  readonly messages = signal<ChatMessage[]>([]);
  readonly places = signal<Place[]>([]);
  readonly mapCenter = signal<UserLocation | null>(null);
  readonly selectedPlaceId = signal<string | null>(null);
  readonly loading = signal<boolean>(false);

  constructor(private http: HttpClient) {}

  send(message: string, userLocation?: UserLocation): Observable<ChatResponse> {
    const body: ChatRequest = {
      message,
      history: this.messages(),
      ...(userLocation && { user_location: userLocation }),
    };
    return this.http.post<ChatResponse>(`${environment.apiBaseUrl}/chat`, body);
  }

  appendUser(content: string): void {
    this.messages.update((m) => [...m, { role: 'user', content }]);
  }

  appendAssistant(content: string): void {
    this.messages.update((m) => [...m, { role: 'assistant', content }]);
  }

  setPlaces(places: Place[], center: UserLocation | null): void {
    this.places.set(places);
    this.mapCenter.set(center);
    this.selectedPlaceId.set(null);
  }

  selectPlace(placeId: string | null): void {
    this.selectedPlaceId.set(placeId);
  }
}
