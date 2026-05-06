within ETAFactoryThemalSupplySystems.Strategies.Strategy.Methods;
model SetTemperatures
    extends ThermalSystemsControlLib.BaseClasses.Icons.Methods_Icon;
  input Interfaces.localSetParametersStrategy localSetParameters annotation (Placement(transformation(extent={{-120,-10},{-100,10}})));
  output Interfaces.BaseStrategyState localState annotation (Placement(transformation(extent={{100,-8},{120,12}})));
equation
  if not localSetParameters.bProductionModeActivated then
    localState.fTargetTemperature_HNHT_Heating = 55;
    localState.fTargetTemperature_HNHT_Cooling = 65;
    localState.fTargetTemperature_HNLT_Cooling = 46;
    localState.fTargetTemperature_HNLT_Heating = 40;
    localState.fTargetTemperature_CN = 15;

    localState.aTemperatureLimits_HNHT = {40,85};
    localState.aTemperatureLimits_HNLT = {25,55};
    localState.aTemperatureLimits_CN = {10,25};
  else
    localState.fTargetTemperature_HNHT_Heating = 70;
    localState.fTargetTemperature_HNHT_Cooling = 80;
    localState.fTargetTemperature_HNLT_Cooling = 40;
    localState.fTargetTemperature_HNLT_Heating = 34;
    localState.fTargetTemperature_CN = 15;

    localState.aTemperatureLimits_HNHT = {45,85};
    localState.aTemperatureLimits_HNLT = {10,50};
    localState.aTemperatureLimits_CN = {10,25};
  end if;
  localState.fFeedTemperature_HNHT = localState.fTargetTemperature_HNHT_Heating+4;
  localState.fFeedTemperature_HNLT_Heating = localState.fTargetTemperature_HNLT_Heating+4;
  localState.fFeedTemperature_HNLT_Cooling = localState.fTargetTemperature_HNLT_Cooling-6;
  localState.fFeedTemperature_CN = localState.fTargetTemperature_CN-5;

  localState.fTargetTemperature_ProductionHall = 21;
  localState.bProductionModeActivated = localSetParameters.bProductionModeActivated;
  localState.bHeatingModeActivated = localSetParameters.bHeatingModeActivated;
  annotation (Icon(coordinateSystem(preserveAspectRatio=false)), Diagram(coordinateSystem(preserveAspectRatio=false)));
end SetTemperatures;
