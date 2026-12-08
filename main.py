from engine.simulation import TycoonSimulation


if __name__ == "__main__":
    print("Initializing headless Roblox gameplay environment...")
    sim = TycoonSimulation(dt=0.05)
    sim.move_to_training_station("station_1")
    bag_z = sim.player.target_z
    travel_time = abs(bag_z - sim.player.pos_z) / sim.player.walkspeed
    sim.run_for(travel_time)
    sim.start_training("station_1")
    results = sim.run_for(5.0)

    print(f"Simulation finished at {sim.elapsed_time:.2f} seconds.")
    print(f"Training events recorded: {sum(len(row['events']) for row in results)}")
    print("Final observation:")
    print(sim.get_telemetry_snapshot())
