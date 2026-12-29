"""PhotoServe entry point: starts the photo worker, the image server, the dashboard and the MQTT client."""
import frame
import web

if __name__ == "__main__":
    frame.start_photo_worker()
    frame.start_image_server()
    web.start_dashboard()
    frame.run_mqtt()
