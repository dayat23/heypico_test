import {
  Component,
  ViewChild,
  effect,
  inject,
  signal,
  AfterViewInit,
} from '@angular/core';
import { CommonModule } from '@angular/common';
import {
  GoogleMap,
  MapMarker,
  MapInfoWindow,
} from '@angular/google-maps';
import { ChatService, Place } from '../../services/chat.service';

/**
 * Default center: Surabaya, Indonesia. Used when no places have been searched
 * yet and the user has not provided their location.
 */
const DEFAULT_CENTER = { lat: -7.2575, lng: 112.7521 };

@Component({
  selector: 'app-map',
  standalone: true,
  imports: [CommonModule, GoogleMap, MapMarker, MapInfoWindow],
  templateUrl: './map.component.html',
  styleUrls: ['./map.component.css'],
})
export class MapComponent implements AfterViewInit {
  private readonly chat = inject(ChatService);

  @ViewChild(GoogleMap) map?: GoogleMap;
  @ViewChild(MapInfoWindow) infoWindow?: MapInfoWindow;

  protected center = signal<google.maps.LatLngLiteral>(DEFAULT_CENTER);
  protected zoom = signal<number>(12);
  protected activePlace = signal<Place | null>(null);

  protected readonly mapOptions: google.maps.MapOptions = {
    disableDefaultUI: false,
    mapTypeControl: false,
    streetViewControl: false,
    fullscreenControl: true,
    zoomControl: true,
    clickableIcons: false,
  };

  constructor() {
    // React to new places — fit bounds to show all markers.
    effect(() => {
      const places = this.chat.places();
      const mapCenter = this.chat.mapCenter();
      if (places.length > 0 && this.map?.googleMap) {
        this.fitToPlaces(places);
      } else if (mapCenter) {
        this.center.set({ lat: mapCenter.lat, lng: mapCenter.lng });
        this.zoom.set(14);
      }
    });

    // React to a selected place — pan + open its info window.
    effect(() => {
      const selectedId = this.chat.selectedPlaceId();
      if (!selectedId) {
        this.activePlace.set(null);
        return;
      }
      const place = this.chat.places().find((p) => p.place_id === selectedId);
      if (place && this.map?.googleMap) {
        this.map.googleMap.panTo({ lat: place.lat, lng: place.lng });
        this.activePlace.set(place);
      }
    });
  }

  ngAfterViewInit(): void {
    // If places already exist by the time the map mounts, fit them.
    const places = this.chat.places();
    if (places.length > 0) {
      // Defer one tick so the map instance is fully ready
      setTimeout(() => this.fitToPlaces(places), 0);
    }
  }

  private fitToPlaces(places: Place[]): void {
    if (!this.map?.googleMap) return;
    const bounds = new google.maps.LatLngBounds();
    for (const p of places) {
      bounds.extend({ lat: p.lat, lng: p.lng });
    }
    this.map.googleMap.fitBounds(bounds, 80);
    // For single result, don't zoom too far in
    if (places.length === 1) {
      // fitBounds with one point zooms to max; pull back
      setTimeout(() => {
        if (this.map?.googleMap && (this.map.googleMap.getZoom() ?? 0) > 16) {
          this.map.googleMap.setZoom(15);
        }
      }, 100);
    }
  }

  protected onMarkerClick(place: Place, marker: MapMarker): void {
    this.activePlace.set(place);
    this.chat.selectPlace(place.place_id);
    if (this.infoWindow) {
      this.infoWindow.open(marker);
    }
  }

  protected get places(): Place[] {
    return this.chat.places();
  }
}
